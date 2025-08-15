#!/usr/bin/env python3
"""
MCP服务器启动脚本 - 修复版
"""

import asyncio
import logging
from typing import Any

from mcp.server.models import InitializationOptions
from mcp.server import NotificationOptions, Server
from mcp.server.stdio import stdio_server
from mcp.types import (
    TextContent,
    Tool,
)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# 创建服务器实例
server = Server("food-god-mcp-server")

@server.list_tools()
async def handle_list_tools() -> list[Tool]:
    """
    列出可用的工具
    """
    return [
        Tool(
            name="echo",
            description="回显输入的文本",
            inputSchema={
                "type": "object",
                "properties": {
                    "text": {
                        "type": "string",
                        "description": "要回显的文本",
                    }
                },
                "required": ["text"],
            },
        ),
        Tool(
            name="weather_query",
            description="查询天气信息",
            inputSchema={
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "城市名称",
                    }
                },
                "required": ["location"],
            },
        ),
        Tool(
            name="web_search",
            description="搜索网络信息",
            inputSchema={
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "搜索查询",
                    }
                },
                "required": ["query"],
            },
        ),
        Tool(
            name="calculator",
            description="执行数学计算",
            inputSchema={
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "数学表达式",
                    }
                },
                "required": ["expression"],
            },
        ),
    ]

@server.call_tool()
async def handle_call_tool(name: str, arguments: dict[str, Any] | None) -> list[TextContent]:
    """
    处理工具调用
    """
    if arguments is None:
        arguments = {}
    
    try:
        if name == "echo":
            text = arguments.get("text", "")
            return [TextContent(type="text", text=f"Echo: {text}")]
        
        elif name == "weather_query":
            location = arguments.get("location", "")
            # 模拟天气查询
            weather_info = f"模拟天气信息 - {location}: 晴天，温度 25°C"
            return [TextContent(type="text", text=weather_info)]
        
        elif name == "web_search":
            query = arguments.get("query", "")
            # 模拟网络搜索
            search_result = f"模拟搜索结果 - 查询: {query}\n1. 相关结果1\n2. 相关结果2\n3. 相关结果3"
            return [TextContent(type="text", text=search_result)]
        
        elif name == "calculator":
            expression = arguments.get("expression", "")
            try:
                # 简单的数学计算（仅支持基本运算）
                result = eval(expression)
                return [TextContent(type="text", text=f"计算结果: {expression} = {result}")]
            except Exception as e:
                return [TextContent(type="text", text=f"计算错误: {str(e)}")]
        
        else:
            return [TextContent(type="text", text=f"未知工具: {name}")]
    
    except Exception as e:
        logger.error(f"工具调用异常: {e}")
        return [TextContent(type="text", text=f"工具执行错误: {str(e)}")]

async def main():
    """主函数"""
    try:
        logger.info("启动MCP服务器: food-god-mcp-server v1.0.0")
        logger.info("启用的工具: ['echo', 'weather_query', 'web_search', 'calculator']")
        
        # 运行服务器
        async with stdio_server() as (read_stream, write_stream):
            await server.run(
                read_stream,
                write_stream,
                InitializationOptions(
                    server_name="food-god-mcp-server",
                    server_version="1.0.0",
                    capabilities=server.get_capabilities(
                        notification_options=NotificationOptions(),
                        experimental_capabilities={},
                    ),
                ),
            )
        
    except Exception as e:
        logger.error(f"MCP服务器运行异常: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main())