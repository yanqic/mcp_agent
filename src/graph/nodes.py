"""LangGraph节点定义"""

from typing import List, Dict, Any, Optional, Union
from pydantic import BaseModel, Field
from enum import Enum
import logging

from ..ai.models import ChatMessage, ToolDefinition, ToolCall
from ..ai.client import AIClient
from ..mcp_server.manager import mcp_manager
from ..mcp_server.base import ToolResult

logger = logging.getLogger(__name__)


class NodeType(str, Enum):
    """节点类型枚举"""
    ANALYZE = "analyze"
    TOOL_CALL = "tool_call"
    RESPONSE = "response"
    END = "end"


class WorkflowState(BaseModel):
    """工作流状态"""
    
    # 消息历史
    messages: List[ChatMessage] = Field(default_factory=list, description="消息历史")
    
    # 用户输入
    user_input: str = Field(default="", description="用户输入")
    
    # 当前节点
    current_node: NodeType = Field(default=NodeType.ANALYZE, description="当前节点")
    
    # 工具相关
    available_tools: List[ToolDefinition] = Field(default_factory=list, description="可用工具")
    pending_tool_calls: List[ToolCall] = Field(default_factory=list, description="待执行的工具调用")
    tool_results: List[ToolResult] = Field(default_factory=list, description="工具执行结果")
    
    # 分析结果
    needs_tools: bool = Field(default=False, description="是否需要工具")
    analysis_reasoning: str = Field(default="", description="分析推理")
    
    # 最终响应
    final_response: str = Field(default="", description="最终响应")
    
    # 错误信息
    error: Optional[str] = Field(default=None, description="错误信息")
    
    # 元数据
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")
    
    def add_message(self, message: ChatMessage) -> None:
        """添加消息"""
        self.messages.append(message)
    
    def get_conversation_history(self) -> List[ChatMessage]:
        """获取对话历史"""
        return self.messages.copy()
    
    def set_error(self, error: str) -> None:
        """设置错误"""
        self.error = error
        logger.error(f"Workflow error: {error}")
    
    def clear_error(self) -> None:
        """清除错误"""
        self.error = None


class NodeResult(BaseModel):
    """节点执行结果"""
    
    success: bool = Field(description="执行是否成功")
    next_node: Optional[NodeType] = Field(default=None, description="下一个节点")
    data: Dict[str, Any] = Field(default_factory=dict, description="结果数据")
    error: Optional[str] = Field(default=None, description="错误信息")
    
    @classmethod
    def success_result(cls, next_node: Optional[NodeType] = None, **data) -> "NodeResult":
        """创建成功结果"""
        return cls(success=True, next_node=next_node, data=data)
    
    @classmethod
    def error_result(cls, error: str, next_node: Optional[NodeType] = None) -> "NodeResult":
        """创建错误结果"""
        return cls(success=False, error=error, next_node=next_node)


class BaseNode:
    """基础节点类"""
    
    def __init__(self, node_type: NodeType):
        self.node_type = node_type
    
    async def execute(self, state: WorkflowState) -> NodeResult:
        """执行节点"""
        raise NotImplementedError


class AnalyzeNode(BaseNode):
    """分析节点 - 判断是否需要调用工具"""
    
    def __init__(self, ai_client: AIClient):
        super().__init__(NodeType.ANALYZE)
        self.ai_client = ai_client
    
    async def execute(self, state: WorkflowState) -> NodeResult:
        """分析用户输入，判断是否需要工具"""
        try:
            # 构建分析提示
            analysis_prompt = self._build_analysis_prompt(state.user_input, state.available_tools)
            
            # 构建消息
            messages = [
                ChatMessage.system(analysis_prompt),
                ChatMessage.user(state.user_input)
            ]
            
            # 调用AI进行分析
            response = await self.ai_client.chat_completion(
                messages=messages,
                tools=state.available_tools if state.available_tools else None,
                tool_choice="auto" if state.available_tools else None,
                temperature=0.3  # 降低温度以获得更一致的分析结果
            )
            
            # 检查是否有工具调用
            if response.tool_calls:
                state.pending_tool_calls = response.tool_calls
                state.needs_tools = True
                state.analysis_reasoning = "AI决定调用工具来获取信息"
                
                # 添加助手消息到历史
                state.add_message(ChatMessage.assistant(
                    content=response.content,
                    tool_calls=response.tool_calls
                ))
                
                return NodeResult.success_result(
                    next_node=NodeType.TOOL_CALL,
                    needs_tools=True,
                    tool_calls=len(response.tool_calls)
                )
            else:
                state.needs_tools = False
                state.analysis_reasoning = "AI认为不需要调用工具"
                state.final_response = response.content or "我无法为您提供有用的回答。"
                
                # 添加助手消息到历史
                state.add_message(ChatMessage.assistant(content=state.final_response))
                
                return NodeResult.success_result(
                    next_node=NodeType.RESPONSE,
                    needs_tools=False,
                    response=state.final_response
                )
        
        except Exception as e:
            error_msg = f"分析节点执行失败: {str(e)}"
            logger.error(error_msg, exc_info=True)
            state.set_error(error_msg)
            return NodeResult.error_result(error_msg, NodeType.END)
    
    def _build_analysis_prompt(self, user_input: str, available_tools: List[ToolDefinition]) -> str:
        """构建分析提示"""
        base_prompt = """
你是一个智能助手，需要分析用户的问题并决定是否需要调用工具来获取信息。

分析规则：
1. 如果用户询问实时信息（如天气、新闻、股价等），需要调用相应工具
2. 如果用户需要搜索信息或查找资料，需要调用搜索工具
3. 如果用户需要计算，需要调用计算器工具
4. 如果用户询问的是常识性问题或不需要实时数据，可以直接回答
5. 如果不确定，优先选择调用工具获取准确信息

工具调用格式：
如果需要调用工具，请使用以下格式之一：
1. <tool_code>函数名(参数)</tool_code>
2. <tool=工具名><parameter=参数名>参数值</parameter></tool>
3. <tool=工具名><参数名=参数值></tool>
4. <tool>工具名</tool>

示例：
- 天气查询：<tool_code>weather_query(location="北京", date="今天")</tool_code>
- 或者：<tool=weather_query><parameter=location>北京</parameter><parameter=date>今天</parameter></tool>
- 或者：<tool=weather_query><location=北京><date=今天></tool>
- 或者：<tool>weather_query</tool>

请根据用户输入决定是否需要调用工具。如果需要，请调用相应的工具；如果不需要，请直接回答用户的问题。
"""
        
        if available_tools:
            tools_info = "\n\n可用工具：\n"
            for tool in available_tools:
                tools_info += f"- {tool.function.name}: {tool.function.description}\n"
                if tool.function.parameters and 'properties' in tool.function.parameters:
                    params_info = "  参数："
                    for param_name, param_info in tool.function.parameters['properties'].items():
                        param_desc = param_info.get('description', '')
                        params_info += f" {param_name}({param_desc})"
                    tools_info += params_info + "\n"
            base_prompt += tools_info
        
        return base_prompt


class ToolCallNode(BaseNode):
    """工具调用节点"""
    
    def __init__(self):
        super().__init__(NodeType.TOOL_CALL)
    
    async def execute(self, state: WorkflowState) -> NodeResult:
        """执行工具调用"""
        try:
            if not state.pending_tool_calls:
                logger.warning("工具调用节点: 没有待执行的工具调用")
                return NodeResult.error_result("没有待执行的工具调用", NodeType.END)
            
            tool_names = [tc.name for tc in state.pending_tool_calls]
            logger.info(f"工具调用节点开始执行 - 待执行工具数量: {len(state.pending_tool_calls)}, 工具列表: {tool_names}")
            
            # 执行所有工具调用
            tool_results = []
            for i, tool_call in enumerate(state.pending_tool_calls, 1):
                try:
                    logger.info(f"执行第{i}个工具 - 工具名: {tool_call.name}, 参数: {tool_call.arguments}")
                    
                    # 执行工具
                    result = await mcp_manager.execute_tool(
                        tool_call.name,
                        **tool_call.arguments
                    )
                    
                    # 在结果的metadata中添加工具信息
                    result.metadata.update({
                        'tool_name': tool_call.name,
                        'parameters': tool_call.arguments,
                        'tool_call_id': tool_call.id
                    })
                    
                    tool_results.append(result)
                    
                    if result.success:
                        logger.info(f"第{i}个工具执行成功 - 工具名: {tool_call.name}")
                    else:
                        logger.warning(f"第{i}个工具执行失败 - 工具名: {tool_call.name}, 错误: {result.error}")
                    
                    # 添加工具结果消息到历史
                    result_content = self._format_tool_result(result)
                    state.add_message(ChatMessage.tool(
                        content=result_content,
                        tool_call_id=tool_call.id,
                        name=tool_call.name
                    ))
                    
                except Exception as e:
                    error_msg = f"工具 {tool_call.name} 执行失败: {str(e)}"
                    logger.error(f"第{i}个工具执行异常 - 工具名: {tool_call.name}, 错误: {str(e)}")
                    
                    # 添加错误结果
                    error_result = ToolResult(
                        success=False, 
                        error=error_msg,
                        metadata={
                            'tool_name': tool_call.name,
                            'parameters': tool_call.arguments,
                            'tool_call_id': tool_call.id
                        }
                    )
                    tool_results.append(error_result)
                    
                    state.add_message(ChatMessage.tool(
                        content=f"工具执行失败: {error_msg}",
                        tool_call_id=tool_call.id,
                        name=tool_call.name
                    ))
            
            state.tool_results = tool_results
            state.pending_tool_calls = []  # 清空待执行的工具调用
            
            # 检查是否有成功的工具结果
            successful_results = [r for r in tool_results if r.success]
            
            # 统计执行结果
            success_count = len(successful_results)
            failed_count = len(tool_results) - success_count
            logger.info(f"工具调用节点执行完成 - 总数: {len(tool_results)}, 成功: {success_count}, 失败: {failed_count}")
            
            if successful_results:
                return NodeResult.success_result(
                    next_node=NodeType.RESPONSE,
                    successful_tools=len(successful_results),
                    total_tools=len(tool_results)
                )
            else:
                # 所有工具都失败了
                state.set_error("所有工具调用都失败了")
                return NodeResult.success_result(
                    next_node=NodeType.RESPONSE,
                    successful_tools=0,
                    total_tools=len(tool_results)
                )
        
        except Exception as e:
            error_msg = f"工具调用节点执行失败: {str(e)}"
            logger.error(error_msg, exc_info=True)
            state.set_error(error_msg)
            return NodeResult.error_result(error_msg, NodeType.END)
    
    def _format_tool_result(self, result: ToolResult) -> str:
        """格式化工具结果"""
        if result.success:
            if isinstance(result.data, dict):
                # 格式化字典数据
                formatted_data = []
                for key, value in result.data.items():
                    formatted_data.append(f"{key}: {value}")
                return "\n".join(formatted_data)
            else:
                return str(result.data)
        else:
            return f"错误: {result.error}"


class ResponseNode(BaseNode):
    """响应节点 - 生成最终回答"""
    
    def __init__(self, ai_client: AIClient):
        super().__init__(NodeType.RESPONSE)
        self.ai_client = ai_client
    
    async def execute(self, state: WorkflowState) -> NodeResult:
        """生成最终响应"""
        try:
            # 如果已经有最终响应（直接回答的情况），直接返回
            if state.final_response and not state.tool_results:
                return NodeResult.success_result(
                    next_node=NodeType.END,
                    response=state.final_response
                )
            
            # 构建响应生成提示
            response_prompt = self._build_response_prompt(state)
            
            # 构建消息历史
            messages = [ChatMessage.system(response_prompt)] + state.get_conversation_history()
            
            # 生成最终响应
            response = await self.ai_client.chat_completion(
                messages=messages,
                temperature=0.7
            )
            
            state.final_response = response.content or "抱歉，我无法生成合适的回答。"
            
            # 添加最终响应到历史
            state.add_message(ChatMessage.assistant(content=state.final_response))
            
            return NodeResult.success_result(
                next_node=NodeType.END,
                response=state.final_response
            )
        
        except Exception as e:
            error_msg = f"响应节点执行失败: {str(e)}"
            logger.error(error_msg, exc_info=True)
            state.set_error(error_msg)
            
            # 生成备用响应
            state.final_response = "抱歉，我在处理您的请求时遇到了问题，请稍后再试。"
            
            return NodeResult.success_result(
                next_node=NodeType.END,
                response=state.final_response,
                error=error_msg
            )
    
    def _build_response_prompt(self, state: WorkflowState) -> str:
        """构建响应生成提示"""
        prompt = """
你是一个有用的AI助手。请根据对话历史和工具调用结果，为用户提供准确、有用的回答。

回答要求：
1. 基于工具调用的结果提供准确信息
2. 如果工具调用失败，请诚实告知并提供可能的替代建议
3. 回答要简洁明了，重点突出
4. 使用友好、专业的语调
5. 如果信息不完整，请说明限制

请根据上述对话历史生成最终回答。
"""
        
        # 添加工具结果摘要
        if state.tool_results:
            successful_tools = [r for r in state.tool_results if r.success]
            failed_tools = [r for r in state.tool_results if not r.success]
            
            prompt += f"\n\n工具执行摘要："
            prompt += f"\n- 成功执行: {len(successful_tools)} 个工具"
            prompt += f"\n- 执行失败: {len(failed_tools)} 个工具"
            
            if failed_tools:
                prompt += "\n\n请在回答中适当说明某些信息可能不完整。"
        
        return prompt