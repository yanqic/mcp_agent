"""AI接口数据模型"""

from typing import List, Optional, Dict, Any, Union
from pydantic import BaseModel, Field
from enum import Enum


class MessageRole(str, Enum):
    """消息角色枚举"""
    SYSTEM = "system"
    USER = "user"
    ASSISTANT = "assistant"
    TOOL = "tool"


class ToolCall(BaseModel):
    """工具调用"""
    id: str = Field(description="工具调用ID")
    type: str = Field(default="function", description="调用类型")
    function: Dict[str, Any] = Field(description="函数调用信息")
    
    @property
    def name(self) -> str:
        """获取工具名称"""
        return self.function.get("name", "")
    
    @property
    def arguments(self) -> Dict[str, Any]:
        """获取工具参数"""
        import json
        args_str = self.function.get("arguments", "{}")
        try:
            return json.loads(args_str) if isinstance(args_str, str) else args_str
        except json.JSONDecodeError:
            return {}


class ChatMessage(BaseModel):
    """聊天消息"""
    role: MessageRole = Field(description="消息角色")
    content: Optional[str] = Field(default=None, description="消息内容")
    name: Optional[str] = Field(default=None, description="消息发送者名称")
    tool_calls: Optional[List[ToolCall]] = Field(default=None, description="工具调用列表")
    tool_call_id: Optional[str] = Field(default=None, description="工具调用ID（用于tool角色）")
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        result = {
            "role": self.role.value,
        }
        
        if self.content is not None:
            result["content"] = self.content
        
        if self.name is not None:
            result["name"] = self.name
        
        if self.tool_calls is not None:
            result["tool_calls"] = [call.dict() for call in self.tool_calls]
        
        if self.tool_call_id is not None:
            result["tool_call_id"] = self.tool_call_id
        
        return result
    
    @classmethod
    def system(cls, content: str) -> "ChatMessage":
        """创建系统消息"""
        return cls(role=MessageRole.SYSTEM, content=content)
    
    @classmethod
    def user(cls, content: str) -> "ChatMessage":
        """创建用户消息"""
        return cls(role=MessageRole.USER, content=content)
    
    @classmethod
    def assistant(cls, content: Optional[str] = None, tool_calls: Optional[List[ToolCall]] = None) -> "ChatMessage":
        """创建助手消息"""
        return cls(role=MessageRole.ASSISTANT, content=content, tool_calls=tool_calls)
    
    @classmethod
    def tool(cls, content: str, tool_call_id: str, name: Optional[str] = None) -> "ChatMessage":
        """创建工具消息"""
        return cls(role=MessageRole.TOOL, content=content, tool_call_id=tool_call_id, name=name)


class Usage(BaseModel):
    """Token使用统计"""
    prompt_tokens: int = Field(description="输入token数")
    completion_tokens: int = Field(description="输出token数")
    total_tokens: int = Field(description="总token数")


class Choice(BaseModel):
    """响应选择"""
    index: int = Field(description="选择索引")
    message: ChatMessage = Field(description="消息内容")
    finish_reason: Optional[str] = Field(default=None, description="结束原因")


class ChatResponse(BaseModel):
    """聊天响应"""
    id: str = Field(description="响应ID")
    object: str = Field(default="chat.completion", description="对象类型")
    created: int = Field(description="创建时间戳")
    model: str = Field(description="使用的模型")
    choices: List[Choice] = Field(description="响应选择列表")
    usage: Optional[Usage] = Field(default=None, description="Token使用统计")
    
    @property
    def message(self) -> Optional[ChatMessage]:
        """获取第一个选择的消息"""
        return self.choices[0].message if self.choices else None
    
    @property
    def content(self) -> Optional[str]:
        """获取响应内容"""
        message = self.message
        return message.content if message else None
    
    @property
    def tool_calls(self) -> Optional[List[ToolCall]]:
        """获取工具调用"""
        message = self.message
        return message.tool_calls if message else None
    
    @property
    def finish_reason(self) -> Optional[str]:
        """获取结束原因"""
        return self.choices[0].finish_reason if self.choices else None


class StreamChoice(BaseModel):
    """流式响应选择"""
    index: int = Field(description="选择索引")
    delta: Dict[str, Any] = Field(description="增量内容")
    finish_reason: Optional[str] = Field(default=None, description="结束原因")


class StreamResponse(BaseModel):
    """流式响应"""
    id: str = Field(description="响应ID")
    object: str = Field(default="chat.completion.chunk", description="对象类型")
    created: int = Field(description="创建时间戳")
    model: str = Field(description="使用的模型")
    choices: List[StreamChoice] = Field(description="响应选择列表")


class FunctionDefinition(BaseModel):
    """函数定义"""
    name: str = Field(description="函数名称")
    description: str = Field(description="函数描述")
    parameters: Dict[str, Any] = Field(description="函数参数模式")


class ToolDefinition(BaseModel):
    """工具定义"""
    type: str = Field(default="function", description="工具类型")
    function: FunctionDefinition = Field(description="函数定义")
    
    @classmethod
    def from_mcp_schema(cls, schema: Dict[str, Any]) -> "ToolDefinition":
        """从MCP工具模式创建工具定义"""
        return cls(
            function=FunctionDefinition(
                name=schema["name"],
                description=schema["description"],
                parameters=schema["parameters"]
            )
        )


class ChatRequest(BaseModel):
    """聊天请求"""
    messages: List[ChatMessage] = Field(description="消息列表")
    model: str = Field(description="模型名称")
    temperature: Optional[float] = Field(default=None, description="温度参数")
    max_tokens: Optional[int] = Field(default=None, description="最大token数")
    top_p: Optional[float] = Field(default=None, description="top_p参数")
    frequency_penalty: Optional[float] = Field(default=None, description="频率惩罚")
    presence_penalty: Optional[float] = Field(default=None, description="存在惩罚")
    tools: Optional[List[ToolDefinition]] = Field(default=None, description="可用工具列表")
    tool_choice: Optional[Union[str, Dict[str, Any]]] = Field(default=None, description="工具选择策略")
    stream: bool = Field(default=False, description="是否流式响应")
    
    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        result = {
            "messages": [msg.to_dict() for msg in self.messages],
            "model": self.model,
        }
        
        # 添加非None的可选参数
        optional_fields = [
            "temperature", "max_tokens", "top_p", 
            "frequency_penalty", "presence_penalty", 
            "tool_choice", "stream"
        ]
        
        for field in optional_fields:
            value = getattr(self, field)
            if value is not None:
                result[field] = value
        
        # 处理工具列表
        if self.tools is not None:
            result["tools"] = [tool.dict() for tool in self.tools]
        
        return result