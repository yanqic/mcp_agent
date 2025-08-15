"""LangGraph工作流实现"""

from typing import Dict, Any, Optional, List
import asyncio
import logging
from langgraph.graph import StateGraph, END

from .nodes import (
    WorkflowState, NodeResult, NodeType,
    AnalyzeNode, ToolCallNode, ResponseNode
)
from ..ai.client import AIClient
from ..ai.models import ToolDefinition
from ..mcp_server.manager import mcp_manager
from ..config import settings

logger = logging.getLogger(__name__)


class ChatWorkflow:
    """聊天工作流"""
    
    def __init__(self, ai_client: AIClient):
        self.ai_client = ai_client
        self.graph: Optional[Graph] = None
        self._setup_graph()
    
    def _setup_graph(self) -> None:
        """设置工作流图"""
        try:
            # 创建状态图
            workflow = StateGraph(WorkflowState)
            
            # 创建节点
            analyze_node = AnalyzeNode(self.ai_client)
            tool_call_node = ToolCallNode()
            response_node = ResponseNode(self.ai_client)
            
            # 添加节点
            workflow.add_node("analyze", self._wrap_node(analyze_node))
            workflow.add_node("tool_call", self._wrap_node(tool_call_node))
            workflow.add_node("response", self._wrap_node(response_node))
            
            # 设置入口点
            workflow.set_entry_point("analyze")
            
            # 添加条件边
            workflow.add_conditional_edges(
                "analyze",
                self._analyze_router,
                {
                    "tool_call": "tool_call",
                    "response": "response",
                    "end": END
                }
            )
            
            # 工具调用后总是进入响应节点
            workflow.add_edge("tool_call", "response")
            
            # 响应节点后结束
            workflow.add_edge("response", END)
            
            # 编译图
            self.graph = workflow.compile()
            
            logger.info("Chat workflow graph compiled successfully")
            
        except Exception as e:
            logger.error(f"Failed to setup workflow graph: {e}")
            raise
    
    def _wrap_node(self, node):
        """包装节点以适配LangGraph"""
        async def wrapped_node(state: WorkflowState) -> Dict[str, Any]:
            try:
                result = await node.execute(state)
                
                # 更新状态
                if result.next_node:
                    state.current_node = result.next_node
                
                if result.error:
                    state.set_error(result.error)
                
                # 返回状态更新
                return {
                    "current_node": state.current_node,
                    "error": state.error,
                    "final_response": state.final_response,
                    "needs_tools": state.needs_tools,
                    "pending_tool_calls": state.pending_tool_calls,
                    "tool_results": state.tool_results,
                    "messages": state.messages,
                    "analysis_reasoning": state.analysis_reasoning,
                    "metadata": {**state.metadata, **result.data}
                }
            
            except Exception as e:
                logger.error(f"Node execution failed: {e}")
                state.set_error(f"Node execution failed: {str(e)}")
                return {
                    "current_node": NodeType.END,
                    "error": state.error
                }
        
        return wrapped_node
    
    def _analyze_router(self, state: WorkflowState) -> str:
        """分析节点的路由逻辑"""
        if state.error:
            return "end"
        
        if state.needs_tools and state.pending_tool_calls:
            return "tool_call"
        elif not state.needs_tools or not state.pending_tool_calls:
            return "response"
        else:
            return "end"
    
    async def process_message(self, user_input: str, conversation_history: Optional[List] = None) -> WorkflowState:
        """处理用户消息"""
        try:
            # 创建初始状态
            state = WorkflowState(
                user_input=user_input,
                current_node=NodeType.ANALYZE
            )
            
            # 添加对话历史
            if conversation_history:
                for msg in conversation_history:
                    if isinstance(msg, dict):
                        from ..ai.models import ChatMessage, MessageRole
                        state.add_message(ChatMessage(
                            role=MessageRole(msg.get('role', 'user')),
                            content=msg.get('content', '')
                        ))
                    else:
                        state.add_message(msg)
            
            # 添加当前用户输入
            from ..ai.models import ChatMessage
            state.add_message(ChatMessage.user(user_input))
            
            # 获取可用工具
            state.available_tools = self._get_available_tools()
            
            # 执行工作流
            if self.graph:
                final_state = await self.graph.ainvoke(state)
                
                # 更新状态
                for key, value in final_state.items():
                    if hasattr(state, key):
                        setattr(state, key, value)
                
                logger.info(f"Workflow completed. Final response: {state.final_response[:100]}...")
                return state
            else:
                raise RuntimeError("Workflow graph not initialized")
        
        except Exception as e:
            logger.error(f"Workflow processing failed: {e}")
            
            # 创建错误状态
            error_state = WorkflowState(
                user_input=user_input,
                current_node=NodeType.END,
                final_response="抱歉，我在处理您的请求时遇到了问题，请稍后再试。",
                error=str(e)
            )
            
            return error_state
    
    def _get_available_tools(self) -> List[ToolDefinition]:
        """获取可用工具列表"""
        try:
            tools = []
            tool_schemas = mcp_manager.get_tools_schema()
            
            for schema in tool_schemas:
                tool_def = ToolDefinition.from_mcp_schema(schema)
                tools.append(tool_def)
            
            logger.debug(f"Available tools: {[tool.function.name for tool in tools]}")
            return tools
        
        except Exception as e:
            logger.error(f"Failed to get available tools: {e}")
            return []
    
    async def process_stream(self, user_input: str, conversation_history: Optional[List] = None):
        """流式处理用户消息"""
        try:
            # 创建初始状态
            state = WorkflowState(
                user_input=user_input,
                current_node=NodeType.ANALYZE
            )
            
            # 添加对话历史
            if conversation_history:
                for msg in conversation_history:
                    if isinstance(msg, dict):
                        from ..ai.models import ChatMessage, MessageRole
                        state.add_message(ChatMessage(
                            role=MessageRole(msg.get('role', 'user')),
                            content=msg.get('content', '')
                        ))
                    else:
                        state.add_message(msg)
            
            # 添加当前用户输入
            from ..ai.models import ChatMessage
            state.add_message(ChatMessage.user(user_input))
            
            # 获取可用工具
            state.available_tools = self._get_available_tools()
            
            # 流式执行工作流
            if self.graph:
                async for event in self.graph.astream(state):
                    yield event
            else:
                raise RuntimeError("Workflow graph not initialized")
        
        except Exception as e:
            logger.error(f"Stream workflow processing failed: {e}")
            yield {
                "error": str(e),
                "final_response": "抱歉，我在处理您的请求时遇到了问题，请稍后再试。"
            }
    
    def get_workflow_info(self) -> Dict[str, Any]:
        """获取工作流信息"""
        return {
            "nodes": ["analyze", "tool_call", "response"],
            "entry_point": "analyze",
            "available_tools": len(mcp_manager.list_tools()),
            "tool_names": mcp_manager.list_tools(),
            "ai_model": self.ai_client.config.model,
            "ai_api_url": self.ai_client.config.api_url
        }
    
    async def test_workflow(self) -> bool:
        """测试工作流"""
        try:
            test_input = "你好，请介绍一下你自己"
            result = await self.process_message(test_input)
            
            return (
                result is not None and 
                result.final_response and 
                not result.error
            )
        
        except Exception as e:
            logger.error(f"Workflow test failed: {e}")
            return False
    
    async def close(self):
        """关闭工作流"""
        try:
            await self.ai_client.close()
            logger.info("Workflow closed successfully")
        except Exception as e:
            logger.error(f"Error closing workflow: {e}")


class WorkflowManager:
    """工作流管理器"""
    
    def __init__(self):
        self._workflows: Dict[str, ChatWorkflow] = {}
    
    def create_workflow(self, workflow_id: str, ai_client: AIClient) -> ChatWorkflow:
        """创建工作流"""
        workflow = ChatWorkflow(ai_client)
        self._workflows[workflow_id] = workflow
        logger.info(f"Created workflow: {workflow_id}")
        return workflow
    
    def get_workflow(self, workflow_id: str) -> Optional[ChatWorkflow]:
        """获取工作流"""
        return self._workflows.get(workflow_id)
    
    def remove_workflow(self, workflow_id: str) -> bool:
        """移除工作流"""
        if workflow_id in self._workflows:
            workflow = self._workflows.pop(workflow_id)
            asyncio.create_task(workflow.close())
            logger.info(f"Removed workflow: {workflow_id}")
            return True
        return False
    
    def list_workflows(self) -> List[str]:
        """列出所有工作流"""
        return list(self._workflows.keys())
    
    async def close_all(self):
        """关闭所有工作流"""
        tasks = []
        for workflow in self._workflows.values():
            tasks.append(workflow.close())
        
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        
        self._workflows.clear()
        logger.info("All workflows closed")


# 全局工作流管理器
workflow_manager = WorkflowManager()