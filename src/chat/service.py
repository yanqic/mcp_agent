"""聊天服务核心逻辑"""

import asyncio
import logging
import uuid
from typing import Dict, List, Optional, AsyncGenerator, Any
from datetime import datetime, timedelta

from .models import (
    ChatRequest, ChatResponse, StreamResponse, StreamChunk,
    ConversationHistory, ChatSession, ChatStats, ToolCallInfo,
    ChatType
)
from ..ai.client import AIClient
from ..ai.models import ChatMessage, MessageRole
from ..graph.workflow import ChatWorkflow, workflow_manager
from ..config import settings
from ..mcp_server.manager import mcp_manager

logger = logging.getLogger(__name__)


class ChatService:
    """聊天服务"""
    
    def __init__(self, ai_client: AIClient):
        self.ai_client = ai_client
        self.sessions: Dict[str, ChatSession] = {}
        self.stats = ChatStats()
        self._cleanup_task: Optional[asyncio.Task] = None
        self._start_cleanup_task()
    
    def _start_cleanup_task(self):
        """启动清理任务"""
        if self._cleanup_task is None or self._cleanup_task.done():
            self._cleanup_task = asyncio.create_task(self._periodic_cleanup())
    
    async def _periodic_cleanup(self):
        """定期清理过期会话"""
        while True:
            try:
                await asyncio.sleep(3600)  # 每小时清理一次
                await self._cleanup_expired_sessions()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Cleanup task error: {e}")
    
    async def _cleanup_expired_sessions(self, max_age_hours: int = 24):
        """清理过期会话"""
        try:
            cutoff_time = datetime.now() - timedelta(hours=max_age_hours)
            expired_sessions = []
            
            for session_id, session in self.sessions.items():
                if session.last_activity < cutoff_time:
                    expired_sessions.append(session_id)
            
            for session_id in expired_sessions:
                del self.sessions[session_id]
                logger.info(f"Cleaned up expired session: {session_id}")
            
            if expired_sessions:
                logger.info(f"Cleaned up {len(expired_sessions)} expired sessions")
        
        except Exception as e:
            logger.error(f"Error during session cleanup: {e}")
    
    def get_or_create_session(self, session_id: Optional[str] = None, user_id: Optional[str] = None) -> ChatSession:
        """获取或创建会话"""
        if not session_id:
            session_id = f"session_{uuid.uuid4().hex[:8]}"
        
        if session_id not in self.sessions:
            self.sessions[session_id] = ChatSession(
                session_id=session_id,
                user_id=user_id
            )
            logger.info(f"Created new session: {session_id}")
        
        return self.sessions[session_id]
    
    async def chat(self, request: ChatRequest) -> ChatResponse:
        """处理聊天请求"""
        start_time = datetime.now()
        conversation_id = request.conversation_id or f"conv_{uuid.uuid4().hex[:8]}"
        message_id = f"msg_{uuid.uuid4().hex[:8]}"
        
        try:
            # 获取会话和对话历史
            session = self.get_or_create_session(request.session_id, request.user_id)
            conversation = session.get_or_create_conversation(conversation_id)
            
            # 根据聊天类型处理
            if request.chat_type == ChatType.TOOL_ENHANCED:
                response_content, tools_used, analysis_reasoning = await self._handle_tool_enhanced_chat(
                    request.message, conversation.get_recent_messages()
                )
            elif request.chat_type == ChatType.NORMAL:
                response_content, tools_used, analysis_reasoning = await self._handle_normal_chat(
                    request.message, conversation.get_recent_messages()
                )
            else:
                response_content = "不支持的聊天类型"
                tools_used = []
                analysis_reasoning = None
            
            # 添加消息到对话历史
            conversation.add_message(ChatMessage.user(request.message))
            conversation.add_message(ChatMessage.assistant(response_content))
            
            # 计算处理时间
            processing_time = (datetime.now() - start_time).total_seconds()
            
            # 创建响应
            response = ChatResponse(
                message=response_content,
                conversation_id=conversation_id,
                message_id=message_id,
                tools_used=tools_used,
                needs_tools=len(tools_used) > 0,
                analysis_reasoning=analysis_reasoning,
                processing_time=processing_time,
                metadata={
                    "session_id": session.session_id,
                    "user_id": request.user_id,
                    "chat_type": request.chat_type
                }
            )
            
            # 更新统计
            self.stats.update_stats(response)
            
            logger.info(f"Chat completed: {conversation_id}, tools: {len(tools_used)}, time: {processing_time:.2f}s")
            return response
        
        except Exception as e:
            logger.error(f"Chat processing failed: {e}")
            processing_time = (datetime.now() - start_time).total_seconds()
            
            error_response = ChatResponse(
                message="抱歉，我在处理您的请求时遇到了问题，请稍后再试。",
                conversation_id=conversation_id,
                message_id=message_id,
                success=False,
                error=str(e),
                processing_time=processing_time
            )
            
            self.stats.update_stats(error_response)
            return error_response
    
    async def chat_stream(self, request: ChatRequest) -> AsyncGenerator[StreamChunk, None]:
        """流式聊天"""
        conversation_id = request.conversation_id or f"conv_{uuid.uuid4().hex[:8]}"
        
        try:
            # 获取会话和对话历史
            session = self.get_or_create_session(request.session_id, request.user_id)
            conversation = session.get_or_create_conversation(conversation_id)
            
            # 创建流式响应
            stream_response = StreamResponse(conversation_id=conversation_id)
            
            # 发送开始块
            yield stream_response.add_chunk(
                content="",
                chunk_type="start",
                metadata={"message": "开始处理您的请求..."}
            )
            
            # 根据聊天类型处理
            if request.chat_type == ChatType.TOOL_ENHANCED:
                async for chunk in self._handle_tool_enhanced_stream(
                    request.message, conversation.get_recent_messages(), stream_response
                ):
                    yield chunk
            else:
                async for chunk in self._handle_normal_stream(
                    request.message, conversation.get_recent_messages(), stream_response
                ):
                    yield chunk
            
            # 发送结束块
            yield stream_response.add_chunk(
                content="",
                chunk_type="end",
                metadata={"complete": True, "total_chunks": stream_response.total_chunks}
            )
            
            # 添加消息到对话历史
            conversation.add_message(ChatMessage.user(request.message))
            conversation.add_message(ChatMessage.assistant(stream_response.get_full_content()))
        
        except Exception as e:
            logger.error(f"Stream chat failed: {e}")
            yield StreamChunk(
                chunk_id="error",
                conversation_id=conversation_id,
                content=f"处理请求时发生错误: {str(e)}",
                chunk_type="error"
            )
    
    async def _handle_tool_enhanced_chat(self, user_input: str, history: List[ChatMessage]) -> tuple[str, List[ToolCallInfo], Optional[str]]:
        """处理工具增强聊天"""
        try:
            # 创建工作流
            workflow_id = f"workflow_{uuid.uuid4().hex[:8]}"
            workflow = workflow_manager.create_workflow(workflow_id, self.ai_client)
            
            # 转换历史消息格式
            conversation_history = []
            for msg in history:
                conversation_history.append({
                    "role": msg.role.value,
                    "content": msg.content
                })
            
            # 处理消息
            result = await workflow.process_message(user_input, conversation_history)
            
            # 提取工具调用信息
            tools_used = []
            for tool_result in result.tool_results:
                # tool_result 是 ToolResult 对象，从metadata中获取工具信息
                metadata = tool_result.metadata or {}
                tools_used.append(ToolCallInfo(
                    tool_name=metadata.get('tool_name', 'unknown'),
                    parameters=metadata.get('parameters', {}),
                    result=tool_result.data if tool_result.success else None,
                    success=tool_result.success,
                    error=tool_result.error,
                    execution_time=metadata.get('execution_time', None)
                ))
            
            # 清理工作流
            workflow_manager.remove_workflow(workflow_id)
            
            return result.final_response or "抱歉，我无法处理您的请求。", tools_used, result.analysis_reasoning
        
        except Exception as e:
            logger.error(f"Tool enhanced chat failed: {e}")
            return f"处理请求时发生错误: {str(e)}", [], None
    
    async def _handle_normal_chat(self, user_input: str, history: List[ChatMessage]) -> tuple[str, List[ToolCallInfo], Optional[str]]:
        """处理普通聊天"""
        try:
            # 构建消息列表
            messages = []
            for msg in history:
                messages.append(msg)
            messages.append(ChatMessage.user(user_input))
            
            # 调用AI接口
            response = await self.ai_client.chat_completion(messages)
            
            if response.choices:
                content = response.choices[0].message.content
                return content or "抱歉，我无法生成回复。", [], None
            else:
                return "抱歉，我无法生成回复。", [], None
        
        except Exception as e:
            logger.error(f"Normal chat failed: {e}")
            return f"处理请求时发生错误: {str(e)}", [], None
    
    async def _handle_tool_enhanced_stream(self, user_input: str, history: List[ChatMessage], stream_response: StreamResponse) -> AsyncGenerator[StreamChunk, None]:
        """处理工具增强流式聊天"""
        try:
            # 创建工作流
            workflow_id = f"workflow_{uuid.uuid4().hex[:8]}"
            workflow = workflow_manager.create_workflow(workflow_id, self.ai_client)
            
            # 转换历史消息格式
            conversation_history = []
            for msg in history:
                conversation_history.append({
                    "role": msg.role.value,
                    "content": msg.content
                })
            
            # 流式处理
            async for event in workflow.process_stream(user_input, conversation_history):
                if isinstance(event, dict):
                    if "final_response" in event and event["final_response"]:
                        # 分块发送响应
                        response_text = event["final_response"]
                        chunk_size = 50  # 每块字符数
                        
                        for i in range(0, len(response_text), chunk_size):
                            chunk_content = response_text[i:i + chunk_size]
                            yield stream_response.add_chunk(
                                content=chunk_content,
                                chunk_type="text"
                            )
                            await asyncio.sleep(0.1)  # 模拟流式延迟
                    
                    elif "tool_results" in event and event["tool_results"]:
                        # 发送工具调用信息
                        for tool_result in event["tool_results"]:
                            yield stream_response.add_chunk(
                                content=f"[工具调用] {tool_result.get('tool_name', 'unknown')}",
                                chunk_type="tool_call",
                                metadata=tool_result
                            )
            
            # 清理工作流
            workflow_manager.remove_workflow(workflow_id)
        
        except Exception as e:
            logger.error(f"Tool enhanced stream failed: {e}")
            yield stream_response.add_chunk(
                content=f"处理请求时发生错误: {str(e)}",
                chunk_type="error"
            )
    
    async def _handle_normal_stream(self, user_input: str, history: List[ChatMessage], stream_response: StreamResponse) -> AsyncGenerator[StreamChunk, None]:
        """处理普通流式聊天"""
        try:
            # 构建消息列表
            messages = []
            for msg in history:
                messages.append(msg)
            messages.append(ChatMessage.user(user_input))
            
            # 流式调用AI接口
            async for chunk in self.ai_client.chat_completion_stream(messages):
                if chunk.choices and chunk.choices[0].delta.content:
                    yield stream_response.add_chunk(
                        content=chunk.choices[0].delta.content,
                        chunk_type="text"
                    )
        
        except Exception as e:
            logger.error(f"Normal stream failed: {e}")
            yield stream_response.add_chunk(
                content=f"处理请求时发生错误: {str(e)}",
                chunk_type="error"
            )
    
    def get_conversation_history(self, conversation_id: str, session_id: Optional[str] = None) -> Optional[ConversationHistory]:
        """获取对话历史"""
        if session_id and session_id in self.sessions:
            session = self.sessions[session_id]
            return session.conversations.get(conversation_id)
        
        # 在所有会话中查找
        for session in self.sessions.values():
            if conversation_id in session.conversations:
                return session.conversations[conversation_id]
        
        return None
    
    def clear_conversation(self, conversation_id: str, session_id: Optional[str] = None) -> bool:
        """清空对话历史"""
        if session_id and session_id in self.sessions:
            session = self.sessions[session_id]
            if conversation_id in session.conversations:
                session.conversations[conversation_id].clear_history()
                return True
        
        # 在所有会话中查找
        for session in self.sessions.values():
            if conversation_id in session.conversations:
                session.conversations[conversation_id].clear_history()
                return True
        
        return False
    
    def get_session_info(self, session_id: str) -> Optional[Dict[str, Any]]:
        """获取会话信息"""
        if session_id in self.sessions:
            session = self.sessions[session_id]
            return {
                "session_id": session.session_id,
                "user_id": session.user_id,
                "created_at": session.created_at,
                "last_activity": session.last_activity,
                "active": session.active,
                "conversations": session.list_conversations(),
                "conversation_count": len(session.conversations)
            }
        return None
    
    def get_stats(self) -> ChatStats:
        """获取统计信息"""
        # 更新对话数统计
        total_conversations = sum(len(session.conversations) for session in self.sessions.values())
        self.stats.total_conversations = total_conversations
        
        return self.stats
    
    def list_available_tools(self) -> List[Dict[str, Any]]:
        """列出可用工具"""
        try:
            tools = []
            tool_schemas = mcp_manager.get_tools_schema()
            
            for schema in tool_schemas:
                tools.append({
                    "name": schema.get("name", "unknown"),
                    "description": schema.get("description", ""),
                    "parameters": schema.get("inputSchema", {})
                })
            
            return tools
        except Exception as e:
            logger.error(f"Failed to list tools: {e}")
            return []
    
    async def test_service(self) -> Dict[str, Any]:
        """测试服务"""
        try:
            # 测试AI客户端
            ai_test = await self.ai_client.test_connection()
            
            # 测试MCP管理器
            mcp_test = len(mcp_manager.list_tools()) > 0
            
            # 测试工作流
            workflow_id = "test_workflow"
            workflow = workflow_manager.create_workflow(workflow_id, self.ai_client)
            workflow_test = await workflow.test_workflow()
            workflow_manager.remove_workflow(workflow_id)
            
            return {
                "ai_client": ai_test,
                "mcp_manager": mcp_test,
                "workflow": workflow_test,
                "available_tools": len(self.list_available_tools()),
                "active_sessions": len(self.sessions),
                "service_status": "healthy" if all([ai_test, mcp_test, workflow_test]) else "degraded"
            }
        
        except Exception as e:
            logger.error(f"Service test failed: {e}")
            return {
                "service_status": "error",
                "error": str(e)
            }
    
    async def close(self):
        """关闭服务"""
        try:
            # 取消清理任务
            if self._cleanup_task and not self._cleanup_task.done():
                self._cleanup_task.cancel()
                try:
                    await self._cleanup_task
                except asyncio.CancelledError:
                    pass
            
            # 关闭所有工作流
            await workflow_manager.close_all()
            
            # 关闭AI客户端
            await self.ai_client.close()
            
            # 清空会话
            self.sessions.clear()
            
            logger.info("Chat service closed successfully")
        
        except Exception as e:
            logger.error(f"Error closing chat service: {e}")