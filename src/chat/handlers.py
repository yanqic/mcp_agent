"""聊天处理器"""

import asyncio
import logging
from typing import Optional, AsyncGenerator, Dict, Any
from abc import ABC, abstractmethod

from .models import ChatRequest, ChatResponse, StreamChunk
from .service import ChatService
from ..ai.client import AIClient
from ..config import settings

logger = logging.getLogger(__name__)


class BaseHandler(ABC):
    """基础处理器"""
    
    def __init__(self, chat_service: ChatService):
        self.chat_service = chat_service
    
    @abstractmethod
    async def handle(self, request: ChatRequest) -> Any:
        """处理请求"""
        pass


class MessageHandler(BaseHandler):
    """消息处理器"""
    
    async def handle(self, request: ChatRequest) -> ChatResponse:
        """处理单次消息请求"""
        try:
            logger.info(f"Processing message: {request.message[:50]}...")
            response = await self.chat_service.chat(request)
            logger.info(f"Message processed successfully: {response.conversation_id}")
            return response
        
        except Exception as e:
            logger.error(f"Message handling failed: {e}")
            raise


class StreamHandler(BaseHandler):
    """流式处理器"""
    
    async def handle(self, request: ChatRequest) -> AsyncGenerator[StreamChunk, None]:
        """处理流式消息请求"""
        try:
            logger.info(f"Processing stream message: {request.message[:50]}...")
            
            async for chunk in self.chat_service.chat_stream(request):
                yield chunk
            
            logger.info(f"Stream message processed successfully")
        
        except Exception as e:
            logger.error(f"Stream handling failed: {e}")
            # 发送错误块
            yield StreamChunk(
                chunk_id="error",
                conversation_id=request.conversation_id or "unknown",
                content=f"处理请求时发生错误: {str(e)}",
                chunk_type="error"
            )


class BatchHandler(BaseHandler):
    """批量处理器"""
    
    async def handle(self, requests: list[ChatRequest]) -> list[ChatResponse]:
        """批量处理消息请求"""
        try:
            logger.info(f"Processing batch of {len(requests)} messages")
            
            # 并发处理请求
            tasks = []
            for request in requests:
                task = asyncio.create_task(self.chat_service.chat(request))
                tasks.append(task)
            
            responses = await asyncio.gather(*tasks, return_exceptions=True)
            
            # 处理异常结果
            processed_responses = []
            for i, response in enumerate(responses):
                if isinstance(response, Exception):
                    logger.error(f"Batch request {i} failed: {response}")
                    error_response = ChatResponse(
                        message="处理请求时发生错误",
                        conversation_id=requests[i].conversation_id or f"error_{i}",
                        message_id=f"error_msg_{i}",
                        success=False,
                        error=str(response)
                    )
                    processed_responses.append(error_response)
                else:
                    processed_responses.append(response)
            
            logger.info(f"Batch processing completed: {len(processed_responses)} responses")
            return processed_responses
        
        except Exception as e:
            logger.error(f"Batch handling failed: {e}")
            raise


class ConversationHandler(BaseHandler):
    """对话处理器"""
    
    def __init__(self, chat_service: ChatService):
        super().__init__(chat_service)
        self.active_conversations: Dict[str, Dict[str, Any]] = {}
    
    async def handle(self, request: ChatRequest) -> ChatResponse:
        """处理对话请求"""
        try:
            # 如果没有对话ID，创建新对话
            if not request.conversation_id:
                conversation_id = await self.start_conversation()
                request.conversation_id = conversation_id
            
            # 继续对话
            return await self.continue_conversation(
                request.conversation_id, 
                request.message, 
                **request.context or {}
            )
        except Exception as e:
            logger.error(f"Conversation handling failed: {e}")
            raise
    
    async def start_conversation(self, session_id: Optional[str] = None, user_id: Optional[str] = None) -> str:
        """开始新对话"""
        try:
            import uuid
            conversation_id = f"conv_{uuid.uuid4().hex[:8]}"
            
            # 获取或创建会话
            session = self.chat_service.get_or_create_session(session_id, user_id)
            conversation = session.get_or_create_conversation(conversation_id)
            
            # 记录活跃对话
            self.active_conversations[conversation_id] = {
                "session_id": session.session_id,
                "user_id": user_id,
                "created_at": conversation.created_at,
                "message_count": 0
            }
            
            logger.info(f"Started new conversation: {conversation_id}")
            return conversation_id
        
        except Exception as e:
            logger.error(f"Failed to start conversation: {e}")
            raise
    
    async def continue_conversation(self, conversation_id: str, message: str, **kwargs) -> ChatResponse:
        """继续对话"""
        try:
            if conversation_id not in self.active_conversations:
                raise ValueError(f"Conversation {conversation_id} not found or not active")
            
            # 创建请求
            request = ChatRequest(
                message=message,
                conversation_id=conversation_id,
                **kwargs
            )
            
            # 处理消息
            response = await self.chat_service.chat(request)
            
            # 更新对话信息
            if conversation_id in self.active_conversations:
                self.active_conversations[conversation_id]["message_count"] += 1
                self.active_conversations[conversation_id]["last_message"] = message[:50]
            
            logger.info(f"Continued conversation: {conversation_id}")
            return response
        
        except Exception as e:
            logger.error(f"Failed to continue conversation {conversation_id}: {e}")
            raise
    
    async def end_conversation(self, conversation_id: str) -> bool:
        """结束对话"""
        try:
            if conversation_id in self.active_conversations:
                del self.active_conversations[conversation_id]
                logger.info(f"Ended conversation: {conversation_id}")
                return True
            return False
        
        except Exception as e:
            logger.error(f"Failed to end conversation {conversation_id}: {e}")
            return False
    
    def get_conversation_info(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        """获取对话信息"""
        if conversation_id in self.active_conversations:
            info = self.active_conversations[conversation_id].copy()
            
            # 获取详细历史
            history = self.chat_service.get_conversation_history(conversation_id)
            if history:
                info.update({
                    "total_messages": len(history.messages),
                    "last_updated": history.updated_at,
                    "recent_messages": [
                        {
                            "role": msg.role.value,
                            "content": msg.content[:100] + "..." if len(msg.content) > 100 else msg.content
                        }
                        for msg in history.get_recent_messages(5)
                    ]
                })
            
            return info
        return None
    
    def list_active_conversations(self) -> list[str]:
        """列出活跃对话"""
        return list(self.active_conversations.keys())


class ContextHandler(BaseHandler):
    """上下文处理器"""
    
    def __init__(self, chat_service: ChatService, max_context_length: int = 4000):
        super().__init__(chat_service)
        self.max_context_length = max_context_length
        self.context_cache: Dict[str, Dict[str, Any]] = {}
    
    async def handle_with_context(self, request: ChatRequest, context: Optional[Dict[str, Any]] = None) -> ChatResponse:
        """带上下文处理请求"""
        try:
            # 获取或创建上下文
            conversation_id = request.conversation_id or "default"
            
            if conversation_id not in self.context_cache:
                self.context_cache[conversation_id] = {
                    "context": context or {},
                    "message_count": 0,
                    "last_topics": [],
                    "user_preferences": {}
                }
            
            # 更新上下文
            current_context = self.context_cache[conversation_id]
            if context:
                current_context["context"].update(context)
            
            # 分析消息主题
            topics = await self._extract_topics(request.message)
            current_context["last_topics"] = topics[-5:]  # 保留最近5个主题
            
            # 添加上下文到请求
            if request.context is None:
                request.context = {}
            request.context.update(current_context["context"])
            request.context["topics"] = current_context["last_topics"]
            
            # 处理请求
            response = await self.chat_service.chat(request)
            
            # 更新上下文统计
            current_context["message_count"] += 1
            
            # 从响应中提取用户偏好
            await self._update_user_preferences(conversation_id, request.message, response.message)
            
            logger.info(f"Handled message with context: {conversation_id}")
            return response
        
        except Exception as e:
            logger.error(f"Context handling failed: {e}")
            raise
    
    async def _extract_topics(self, message: str) -> list[str]:
        """提取消息主题"""
        try:
            # 简单的主题提取逻辑
            keywords = ["天气", "新闻", "搜索", "计算", "翻译", "音乐", "电影", "美食", "旅游", "购物"]
            topics = []
            
            message_lower = message.lower()
            for keyword in keywords:
                if keyword in message_lower:
                    topics.append(keyword)
            
            return topics
        
        except Exception as e:
            logger.error(f"Topic extraction failed: {e}")
            return []
    
    async def _update_user_preferences(self, conversation_id: str, user_message: str, ai_response: str):
        """更新用户偏好"""
        try:
            if conversation_id in self.context_cache:
                preferences = self.context_cache[conversation_id]["user_preferences"]
                
                # 简单的偏好学习逻辑
                if "详细" in user_message or "具体" in user_message:
                    preferences["detail_level"] = "high"
                elif "简单" in user_message or "简洁" in user_message:
                    preferences["detail_level"] = "low"
                
                if "中文" in user_message:
                    preferences["language"] = "chinese"
                elif "english" in user_message.lower():
                    preferences["language"] = "english"
        
        except Exception as e:
            logger.error(f"Preference update failed: {e}")
    
    def get_context(self, conversation_id: str) -> Optional[Dict[str, Any]]:
        """获取上下文"""
        return self.context_cache.get(conversation_id)
    
    def clear_context(self, conversation_id: str) -> bool:
        """清空上下文"""
        if conversation_id in self.context_cache:
            del self.context_cache[conversation_id]
            return True
        return False
    
    def update_context(self, conversation_id: str, context: Dict[str, Any]) -> bool:
        """更新上下文"""
        try:
            if conversation_id not in self.context_cache:
                self.context_cache[conversation_id] = {
                    "context": {},
                    "message_count": 0,
                    "last_topics": [],
                    "user_preferences": {}
                }
            
            self.context_cache[conversation_id]["context"].update(context)
            return True
        
        except Exception as e:
            logger.error(f"Context update failed: {e}")
            return False


class HandlerFactory:
    """处理器工厂"""
    
    @staticmethod
    def create_handler(handler_type: str, chat_service: ChatService, **kwargs) -> BaseHandler:
        """创建处理器"""
        handlers = {
            "message": MessageHandler,
            "stream": StreamHandler,
            "batch": BatchHandler,
            "conversation": ConversationHandler,
            "context": ContextHandler
        }
        
        if handler_type not in handlers:
            raise ValueError(f"Unknown handler type: {handler_type}")
        
        handler_class = handlers[handler_type]
        
        # 特殊处理需要额外参数的处理器
        if handler_type == "context":
            max_context_length = kwargs.get("max_context_length", 4000)
            return handler_class(chat_service, max_context_length)
        else:
            return handler_class(chat_service)
    
    @staticmethod
    def get_available_handlers() -> list[str]:
        """获取可用处理器列表"""
        return ["message", "stream", "batch", "conversation", "context"]