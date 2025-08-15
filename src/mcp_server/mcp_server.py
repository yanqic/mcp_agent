"""基于官方MCP包的服务器实现"""

import asyncio
import logging
from typing import Any, Dict, List, Optional, Sequence

from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    CallToolRequest,
    CallToolResult,
    ListToolsRequest,
    ListToolsResult,
    Tool,
    TextContent,
    ImageContent,
    EmbeddedResource
)

from .base import BaseMCPTool, ToolResult
from .tools import WeatherTool, WebSearchTool, CalculatorTool

logger = logging.getLogger(__name__)


class MCPServer:
    """MCP服务器实现"""
    
    def __init__(self, name: str = "food-god-mcp-server", version: str = "1.0.0"):
        self.name = name
        self.version = version
        self.server = Server(name)
        self._tools: Dict[str, BaseMCPTool] = {}
        self._setup_handlers()
        self._register_default_tools()
    
    def _setup_handlers(self):
        """设置MCP处理器"""
        
        @self.server.list_tools()
        async def list_tools() -> ListToolsResult:
            """列出可用工具"""
            logger.info(f"列出可用工具，共 {len(self._tools)} 个")
            
            tools = []
            for tool_name, tool in self._tools.items():
                schema = tool.get_schema()
                tools.append(Tool(
                    name=schema["name"],
                    description=schema["description"],
                    inputSchema=schema["parameters"]
                ))
            
            return ListToolsResult(tools=tools)
        
        @self.server.call_tool()
        async def call_tool(request: CallToolRequest) -> CallToolResult:
            """调用工具"""
            tool_name = request.name
            arguments = request.arguments or {}
            
            logger.info(f"调用工具 - 工具名: {tool_name}, 参数: {arguments}")
            
            if tool_name not in self._tools:
                logger.error(f"工具未找到 - 工具名: {tool_name}")
                return CallToolResult(
                    content=[
                        TextContent(
                            type="text",
                            text=f"Error: Tool '{tool_name}' not found"
                        )
                    ],
                    isError=True
                )
            
            try:
                tool = self._tools[tool_name]
                result = await tool.execute(**arguments)
                
                if result.success:
                    logger.info(f"工具调用成功 - 工具名: {tool_name}")
                    # 格式化成功结果
                    content = self._format_tool_result(result)
                else:
                    logger.warning(f"工具调用失败 - 工具名: {tool_name}, 错误: {result.error}")
                    content = [
                        TextContent(
                            type="text",
                            text=f"Tool execution failed: {result.error}"
                        )
                    ]
                
                return CallToolResult(
                    content=content,
                    isError=not result.success
                )
                
            except Exception as e:
                logger.error(f"工具调用异常 - 工具名: {tool_name}, 错误: {e}")
                return CallToolResult(
                    content=[
                        TextContent(
                            type="text",
                            text=f"Tool execution error: {str(e)}"
                        )
                    ],
                    isError=True
                )
    
    def _format_tool_result(self, result: ToolResult) -> List[TextContent | ImageContent | EmbeddedResource]:
        """格式化工具结果"""
        content = []
        
        # 添加主要数据
        if result.data:
            if isinstance(result.data, dict):
                # 格式化字典数据
                formatted_data = self._format_dict_data(result.data)
                content.append(TextContent(
                    type="text",
                    text=formatted_data
                ))
            else:
                content.append(TextContent(
                    type="text",
                    text=str(result.data)
                ))
        
        # 添加元数据（如果有）
        if result.metadata:
            metadata_text = f"\n\n元数据: {result.metadata}"
            content.append(TextContent(
                type="text",
                text=metadata_text
            ))
        
        return content
    
    def _format_dict_data(self, data: Dict[str, Any]) -> str:
        """格式化字典数据"""
        if "results" in data and isinstance(data["results"], list):
            # 搜索结果格式化
            formatted = f"查询: {data.get('query', 'N/A')}\n"
            formatted += f"结果数量: {data.get('total_results', len(data['results']))}\n\n"
            
            for i, result in enumerate(data["results"], 1):
                formatted += f"{i}. {result.get('title', 'N/A')}\n"
                formatted += f"   URL: {result.get('url', 'N/A')}\n"
                if result.get('snippet'):
                    formatted += f"   摘要: {result['snippet']}\n"
                formatted += "\n"
            
            return formatted
        else:
            # 通用字典格式化
            import json
            return json.dumps(data, ensure_ascii=False, indent=2)
    
    def register_tool(self, tool: BaseMCPTool):
        """注册工具"""
        self._tools[tool.name] = tool
        logger.info(f"注册MCP工具: {tool.name}")
    
    def _register_default_tools(self):
        """注册默认工具"""
        default_tools = [
            WeatherTool(),
            WebSearchTool(),
            CalculatorTool()
        ]
        
        for tool in default_tools:
            self.register_tool(tool)
    
    async def run_stdio(self):
        """运行stdio服务器"""
        logger.info(f"启动MCP服务器: {self.name} v{self.version}")
        async with stdio_server() as (read_stream, write_stream):
            await self.server.run(
                read_stream,
                write_stream,
                self.server.create_initialization_options()
            )
    
    def get_server_info(self) -> Dict[str, Any]:
        """获取服务器信息"""
        return {
            "name": self.name,
            "version": self.version,
            "tools_count": len(self._tools),
            "available_tools": list(self._tools.keys())
        }


# 创建全局服务器实例
mcp_server = MCPServer()


async def main():
    """主函数"""
    await mcp_server.run_stdio()


if __name__ == "__main__":
    asyncio.run(main())