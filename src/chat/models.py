"""聊天服务数据模型"""

from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field
from enum import Enum
from datetime import datetime

from ..ai.models import ChatMessage, MessageRole


class ChatType(str, Enum):
    """聊天类型"""
    NORMAL = "normal"  # 普通聊天
    TOOL_ENHANCED = "tool_enhanced"  # 工具增强聊天
    STREAM = "stream"  # 流式聊天


class ChatRequest(BaseModel):
    """聊天请求"""
    message: str = Field(..., description="用户消息")
    conversation_id: Optional[str] = Field(None, description="对话ID")
    chat_type: ChatType = Field(ChatType.TOOL_ENHANCED, description="聊天类型")
    stream: bool = Field(False, description="是否流式响应")
    max_tokens: Optional[int] = Field(None, description="最大token数")
    temperature: Optional[float] = Field(None, description="温度参数")
    context: Optional[Dict[str, Any]] = Field(None, description="上下文信息")
    user_id: Optional[str] = Field(None, description="用户ID")
    session_id: Optional[str] = Field(None, description="会话ID")
    
    class Config:
        json_schema_extra = {
            "example": {
                "message": "今天北京的天气怎么样？",
                "conversation_id": "conv_123",
                "chat_type": "tool_enhanced",
                "stream": False,
                "max_tokens": 1000,
                "temperature": 0.7
            }
        }


class ToolCallInfo(BaseModel):
    """工具调用信息"""
    tool_name: str = Field(..., description="工具名称")
    parameters: Dict[str, Any] = Field(..., description="工具参数")
    result: Optional[Any] = Field(None, description="工具执行结果")
    success: bool = Field(True, description="是否执行成功")
    error: Optional[str] = Field(None, description="错误信息")
    execution_time: Optional[float] = Field(None, description="执行时间(秒)")
    
    class Config:
        json_schema_extra = {
            "example": {
                "tool_name": "weather_tool",
                "parameters": {"city": "北京"},
                "result": {"temperature": 25, "weather": "晴天"},
                "success": True,
                "execution_time": 0.5
            }
        }


class ChatResponse(BaseModel):
    """聊天响应"""
    message: str = Field(..., description="AI回复消息")
    conversation_id: str = Field(..., description="对话ID")
    message_id: str = Field(..., description="消息ID")
    timestamp: datetime = Field(default_factory=datetime.now, description="时间戳")
    
    # 工具相关信息
    tools_used: List[ToolCallInfo] = Field(default_factory=list, description="使用的工具")
    needs_tools: bool = Field(False, description="是否需要工具")
    analysis_reasoning: Optional[str] = Field(None, description="分析推理过程")
    
    # 元数据
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")
    processing_time: Optional[float] = Field(None, description="处理时间(秒)")
    token_usage: Optional[Dict[str, int]] = Field(None, description="Token使用情况")
    
    # 状态信息
    success: bool = Field(True, description="是否成功")
    error: Optional[str] = Field(None, description="错误信息")
    
    class Config:
        json_schema_extra = {
            "example": {
                "message": "根据查询结果，今天北京的天气是晴天，温度25°C。",
                "conversation_id": "conv_123",
                "message_id": "msg_456",
                "tools_used": [
                    {
                        "tool_name": "weather_tool",
                        "parameters": {"city": "北京"},
                        "result": {"temperature": 25, "weather": "晴天"},
                        "success": True
                    }
                ],
                "needs_tools": True,
                "processing_time": 2.5,
                "success": True
            }
        }


class StreamChunk(BaseModel):
    """流式响应块"""
    chunk_id: str = Field(..., description="块ID")
    conversation_id: str = Field(..., description="对话ID")
    content: str = Field(..., description="内容")
    chunk_type: str = Field("text", description="块类型: text, tool_call, tool_result, end")
    timestamp: datetime = Field(default_factory=datetime.now, description="时间戳")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")
    
    class Config:
        json_schema_extra = {
            "example": {
                "chunk_id": "chunk_1",
                "conversation_id": "conv_123",
                "content": "根据查询结果",
                "chunk_type": "text",
                "metadata": {"position": 1}
            }
        }


class StreamResponse(BaseModel):
    """流式响应"""
    conversation_id: str = Field(..., description="对话ID")
    chunks: List[StreamChunk] = Field(default_factory=list, description="响应块列表")
    complete: bool = Field(False, description="是否完成")
    total_chunks: int = Field(0, description="总块数")
    tools_used: List[ToolCallInfo] = Field(default_factory=list, description="使用的工具")
    error: Optional[str] = Field(None, description="错误信息")
    
    def add_chunk(self, content: str, chunk_type: str = "text", metadata: Optional[Dict] = None) -> StreamChunk:
        """添加响应块"""
        chunk = StreamChunk(
            chunk_id=f"chunk_{len(self.chunks) + 1}",
            conversation_id=self.conversation_id,
            content=content,
            chunk_type=chunk_type,
            metadata=metadata or {}
        )
        self.chunks.append(chunk)
        self.total_chunks = len(self.chunks)
        return chunk
    
    def get_full_content(self) -> str:
        """获取完整内容"""
        return "".join([chunk.content for chunk in self.chunks if chunk.chunk_type == "text"])


class ConversationHistory(BaseModel):
    """对话历史"""
    conversation_id: str = Field(..., description="对话ID")
    messages: List[ChatMessage] = Field(default_factory=list, description="消息列表")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    updated_at: datetime = Field(default_factory=datetime.now, description="更新时间")
    user_id: Optional[str] = Field(None, description="用户ID")
    session_id: Optional[str] = Field(None, description="会话ID")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")
    
    def add_message(self, message: ChatMessage) -> None:
        """添加消息"""
        self.messages.append(message)
        self.updated_at = datetime.now()
    
    def get_recent_messages(self, limit: int = 10) -> List[ChatMessage]:
        """获取最近的消息"""
        return self.messages[-limit:] if limit > 0 else self.messages
    
    def clear_history(self) -> None:
        """清空历史"""
        self.messages.clear()
        self.updated_at = datetime.now()


class ChatSession(BaseModel):
    """聊天会话"""
    session_id: str = Field(..., description="会话ID")
    user_id: Optional[str] = Field(None, description="用户ID")
    conversations: Dict[str, ConversationHistory] = Field(default_factory=dict, description="对话历史")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    last_activity: datetime = Field(default_factory=datetime.now, description="最后活动时间")
    active: bool = Field(True, description="是否活跃")
    settings: Dict[str, Any] = Field(default_factory=dict, description="会话设置")
    
    def get_or_create_conversation(self, conversation_id: str) -> ConversationHistory:
        """获取或创建对话"""
        if conversation_id not in self.conversations:
            self.conversations[conversation_id] = ConversationHistory(
                conversation_id=conversation_id,
                user_id=self.user_id,
                session_id=self.session_id
            )
        
        self.last_activity = datetime.now()
        return self.conversations[conversation_id]
    
    def remove_conversation(self, conversation_id: str) -> bool:
        """移除对话"""
        if conversation_id in self.conversations:
            del self.conversations[conversation_id]
            self.last_activity = datetime.now()
            return True
        return False
    
    def list_conversations(self) -> List[str]:
        """列出所有对话ID"""
        return list(self.conversations.keys())


class ChatStats(BaseModel):
    """聊天统计"""
    total_messages: int = Field(0, description="总消息数")
    total_conversations: int = Field(0, description="总对话数")
    total_tool_calls: int = Field(0, description="总工具调用数")
    successful_responses: int = Field(0, description="成功响应数")
    failed_responses: int = Field(0, description="失败响应数")
    average_response_time: float = Field(0.0, description="平均响应时间")
    most_used_tools: Dict[str, int] = Field(default_factory=dict, description="最常用工具")
    daily_stats: Dict[str, Dict[str, int]] = Field(default_factory=dict, description="每日统计")
    
    def update_stats(self, response: ChatResponse) -> None:
        """更新统计信息"""
        self.total_messages += 1
        
        if response.success:
            self.successful_responses += 1
        else:
            self.failed_responses += 1
        
        if response.processing_time:
            # 更新平均响应时间
            total_time = self.average_response_time * (self.total_messages - 1) + response.processing_time
            self.average_response_time = total_time / self.total_messages
        
        # 更新工具使用统计
        for tool_info in response.tools_used:
            tool_name = tool_info.tool_name
            self.most_used_tools[tool_name] = self.most_used_tools.get(tool_name, 0) + 1
            self.total_tool_calls += 1
        
        # 更新每日统计
        today = datetime.now().strftime("%Y-%m-%d")
        if today not in self.daily_stats:
            self.daily_stats[today] = {
                "messages": 0,
                "successful": 0,
                "failed": 0,
                "tool_calls": 0
            }
        
        self.daily_stats[today]["messages"] += 1
        if response.success:
            self.daily_stats[today]["successful"] += 1
        else:
            self.daily_stats[today]["failed"] += 1
        
        self.daily_stats[today]["tool_calls"] += len(response.tools_used)