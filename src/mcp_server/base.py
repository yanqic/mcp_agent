"""MCP工具基础类"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
import asyncio
import logging

logger = logging.getLogger(__name__)


class ToolParameter(BaseModel):
    """工具参数定义"""
    
    name: str = Field(description="参数名称")
    type: str = Field(description="参数类型")
    description: str = Field(description="参数描述")
    required: bool = Field(default=True, description="是否必需")
    default: Optional[Any] = Field(default=None, description="默认值")
    enum: Optional[List[str]] = Field(default=None, description="枚举值")


class ToolResult(BaseModel):
    """工具执行结果"""
    
    success: bool = Field(description="执行是否成功")
    data: Optional[Any] = Field(default=None, description="返回数据")
    error: Optional[str] = Field(default=None, description="错误信息")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="元数据")


class BaseMCPTool(ABC):
    """MCP工具基础类"""
    
    def __init__(self, name: str, description: str):
        self.name = name
        self.description = description
        self._parameters: List[ToolParameter] = []
        self._setup_parameters()
    
    @abstractmethod
    def _setup_parameters(self) -> None:
        """设置工具参数"""
        pass
    
    @abstractmethod
    async def execute(self, **kwargs) -> ToolResult:
        """执行工具"""
        pass
    
    def add_parameter(self, param: ToolParameter) -> None:
        """添加参数"""
        self._parameters.append(param)
    
    def get_parameters(self) -> List[ToolParameter]:
        """获取参数列表"""
        return self._parameters.copy()
    
    def get_schema(self) -> Dict[str, Any]:
        """获取工具模式"""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": {
                "type": "object",
                "properties": {
                    param.name: {
                        "type": param.type,
                        "description": param.description,
                        **({
                            "enum": param.enum
                        } if param.enum else {}),
                        **({
                            "default": param.default
                        } if param.default is not None else {})
                    }
                    for param in self._parameters
                },
                "required": [param.name for param in self._parameters if param.required]
            }
        }
    
    def validate_parameters(self, **kwargs) -> Dict[str, Any]:
        """验证参数"""
        validated = {}
        
        for param in self._parameters:
            value = kwargs.get(param.name)
            
            if param.required and value is None:
                raise ValueError(f"Required parameter '{param.name}' is missing")
            
            if value is None and param.default is not None:
                value = param.default
            
            if value is not None:
                # 简单的类型验证
                if param.type == "string" and not isinstance(value, str):
                    value = str(value)
                elif param.type == "integer" and not isinstance(value, int):
                    try:
                        value = int(value)
                    except (ValueError, TypeError):
                        raise ValueError(f"Parameter '{param.name}' must be an integer")
                elif param.type == "number" and not isinstance(value, (int, float)):
                    try:
                        value = float(value)
                    except (ValueError, TypeError):
                        raise ValueError(f"Parameter '{param.name}' must be a number")
                elif param.type == "boolean" and not isinstance(value, bool):
                    if isinstance(value, str):
                        value = value.lower() in ('true', '1', 'yes', 'on')
                    else:
                        value = bool(value)
                
                # 枚举值验证
                if param.enum and value not in param.enum:
                    raise ValueError(f"Parameter '{param.name}' must be one of {param.enum}")
                
                validated[param.name] = value
        
        return validated
    
    async def safe_execute(self, timeout: int = 30, **kwargs) -> ToolResult:
        """安全执行工具（带超时）"""
        try:
            # 验证参数
            validated_params = self.validate_parameters(**kwargs)
            
            # 执行工具
            result = await asyncio.wait_for(
                self.execute(**validated_params),
                timeout=timeout
            )
            
            logger.info(f"Tool '{self.name}' executed successfully")
            return result
            
        except asyncio.TimeoutError:
            error_msg = f"Tool '{self.name}' execution timed out after {timeout} seconds"
            logger.error(error_msg)
            return ToolResult(success=False, error=error_msg)
        
        except Exception as e:
            error_msg = f"Tool '{self.name}' execution failed: {str(e)}"
            logger.error(error_msg, exc_info=True)
            return ToolResult(success=False, error=error_msg)
    
    def __str__(self) -> str:
        return f"MCPTool(name='{self.name}', description='{self.description}')"
    
    def __repr__(self) -> str:
        return self.__str__()