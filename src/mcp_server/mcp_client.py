"""基于官方MCP包的客户端实现"""

import asyncio
import logging
from typing import Any, Dict, List, Optional, Union

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client
from mcp.types import (
    CallToolRequest,
    CallToolResult,
    ListToolsRequest,
    ListToolsResult,
    Tool,
    TextContent
)

logger = logging.getLogger(__name__)


class MCPClient:
    """MCP客户端实现"""
    
    def __init__(self, server_command: List[str], server_env: Optional[Dict[str, str]] = None):
        self.server_command = server_command
        self.server_env = server_env or {}
        self.session: Optional[ClientSession] = None
        self._available_tools: List[Tool] = []
        self._stdio_context = None
    
    async def connect(self):
        """连接到MCP服务器"""
        try:
            logger.info(f"连接MCP服务器 - 命令: {' '.join(self.server_command)}")
            
            server_params = StdioServerParameters(
                command=self.server_command[0],
                args=self.server_command[1:] if len(self.server_command) > 1 else [],
                env=self.server_env
            )
            
            # 使用stdio_client创建连接
            self._stdio_context = stdio_client(server_params)
            read_stream, write_stream = await self._stdio_context.__aenter__()
            
            self.session = ClientSession(read_stream, write_stream)
            await self.session.initialize()
            
            # 获取可用工具列表
            await self._refresh_tools()
            
            logger.info(f"MCP服务器连接成功，可用工具: {len(self._available_tools)}个")
            
        except Exception as e:
            logger.error(f"连接MCP服务器失败: {e}")
            raise
    
    async def disconnect(self):
        """断开连接"""
        if self.session:
            try:
                await self.session.close()
                if self._stdio_context:
                    await self._stdio_context.__aexit__(None, None, None)
                logger.info("MCP服务器连接已断开")
            except Exception as e:
                logger.error(f"断开MCP服务器连接时出错: {e}")
            finally:
                self.session = None
                self._stdio_context = None
                self._available_tools = []
    
    async def _refresh_tools(self):
        """刷新可用工具列表"""
        if not self.session:
            raise RuntimeError("MCP客户端未连接")
        
        try:
            result = await self.session.list_tools()
            self._available_tools = result.tools
            logger.info(f"刷新工具列表成功，共 {len(self._available_tools)} 个工具")
        except Exception as e:
            logger.error(f"刷新工具列表失败: {e}")
            raise
    
    async def list_tools(self) -> List[Dict[str, Any]]:
        """列出可用工具"""
        if not self.session:
            raise RuntimeError("MCP客户端未连接")
        
        tools_info = []
        for tool in self._available_tools:
            tools_info.append({
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.inputSchema
            })
        
        return tools_info
    
    async def call_tool(self, tool_name: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """调用工具"""
        if not self.session:
            raise RuntimeError("MCP客户端未连接")
        
        logger.info(f"调用工具 - 工具名: {tool_name}, 参数: {arguments}")
        
        # 检查工具是否存在
        tool_exists = any(tool.name == tool_name for tool in self._available_tools)
        if not tool_exists:
            logger.error(f"工具不存在 - 工具名: {tool_name}")
            raise ValueError(f"Tool '{tool_name}' not found")
        
        try:
            request = CallToolRequest(
                name=tool_name,
                arguments=arguments or {}
            )
            
            result = await self.session.call_tool(request)
            
            if result.isError:
                logger.warning(f"工具调用失败 - 工具名: {tool_name}")
                error_message = self._extract_text_from_content(result.content)
                return {
                    "success": False,
                    "error": error_message,
                    "data": None
                }
            else:
                logger.info(f"工具调用成功 - 工具名: {tool_name}")
                content_text = self._extract_text_from_content(result.content)
                return {
                    "success": True,
                    "error": None,
                    "data": content_text
                }
                
        except Exception as e:
            logger.error(f"工具调用异常 - 工具名: {tool_name}, 错误: {e}")
            return {
                "success": False,
                "error": str(e),
                "data": None
            }
    
    def _extract_text_from_content(self, content: List[Union[TextContent, Any]]) -> str:
        """从内容中提取文本"""
        text_parts = []
        for item in content:
            if hasattr(item, 'type') and item.type == 'text':
                text_parts.append(item.text)
            elif hasattr(item, 'text'):
                text_parts.append(item.text)
            else:
                text_parts.append(str(item))
        
        return '\n'.join(text_parts)
    
    async def call_tools_batch(self, tool_calls: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """批量调用工具"""
        logger.info(f"批量调用工具 - 工具数量: {len(tool_calls)}")
        
        results = []
        for tool_call in tool_calls:
            tool_name = tool_call.get('name')
            arguments = tool_call.get('arguments', {})
            
            try:
                result = await self.call_tool(tool_name, arguments)
                results.append(result)
            except Exception as e:
                logger.error(f"批量调用工具失败 - 工具名: {tool_name}, 错误: {e}")
                results.append({
                    "success": False,
                    "error": str(e),
                    "data": None
                })
        
        successful_count = sum(1 for r in results if r.get('success', False))
        logger.info(f"批量工具调用完成 - 成功: {successful_count}/{len(results)}")
        
        return results
    
    def get_tool_info(self, tool_name: str) -> Optional[Dict[str, Any]]:
        """获取工具信息"""
        for tool in self._available_tools:
            if tool.name == tool_name:
                return {
                    "name": tool.name,
                    "description": tool.description,
                    "parameters": tool.inputSchema
                }
        return None
    
    def is_connected(self) -> bool:
        """检查是否已连接"""
        return self.session is not None
    
    def get_client_status(self) -> Dict[str, Any]:
        """获取客户端状态"""
        return {
            "connected": self.is_connected(),
            "server_command": self.server_command,
            "available_tools_count": len(self._available_tools),
            "available_tools": [tool.name for tool in self._available_tools]
        }


class MCPClientManager:
    """MCP客户端管理器"""
    
    def __init__(self):
        self._clients: Dict[str, MCPClient] = {}
    
    def create_client(self, client_id: str, server_command: List[str], 
                     server_env: Optional[Dict[str, str]] = None) -> MCPClient:
        """创建客户端"""
        client = MCPClient(server_command, server_env)
        self._clients[client_id] = client
        logger.info(f"创建MCP客户端: {client_id}")
        return client
    
    def get_client(self, client_id: str) -> Optional[MCPClient]:
        """获取客户端"""
        return self._clients.get(client_id)
    
    async def connect_client(self, client_id: str):
        """连接客户端"""
        client = self.get_client(client_id)
        if client:
            await client.connect()
        else:
            raise ValueError(f"Client '{client_id}' not found")
    
    async def disconnect_client(self, client_id: str):
        """断开客户端连接"""
        client = self.get_client(client_id)
        if client:
            await client.disconnect()
    
    async def disconnect_all(self):
        """断开所有客户端连接"""
        for client_id, client in self._clients.items():
            try:
                await client.disconnect()
            except Exception as e:
                logger.error(f"断开客户端 {client_id} 连接时出错: {e}")
    
    def list_clients(self) -> List[str]:
        """列出所有客户端ID"""
        return list(self._clients.keys())
    
    def remove_client(self, client_id: str) -> bool:
        """移除客户端"""
        if client_id in self._clients:
            del self._clients[client_id]
            logger.info(f"移除MCP客户端: {client_id}")
            return True
        return False


# 创建全局客户端管理器
mcp_client_manager = MCPClientManager()