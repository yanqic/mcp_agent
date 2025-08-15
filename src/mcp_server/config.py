"""MCP服务器配置"""

import os
from typing import Dict, List, Optional


class MCPConfig:
    """MCP配置类"""
    
    def __init__(self):
        self.server_name = os.getenv("MCP_SERVER_NAME", "food-god-mcp-server")
        self.server_version = os.getenv("MCP_SERVER_VERSION", "1.0.0")
        self.log_level = os.getenv("MCP_LOG_LEVEL", "INFO")
        
        # 工具配置
        self.enabled_tools = self._get_enabled_tools()
        
        # 搜索工具配置
        self.web_search_config = {
            "default_engine": "duckduckgo",
            "timeout": 10,
            "max_results": 10,
            "default_language": "zh-cn",
            "safe_search": True
        }
        
        # 天气工具配置
        self.weather_config = {
            "api_key": os.getenv("WEATHER_API_KEY"),
            "api_url": "https://api.openweathermap.org/data/2.5",
            "timeout": 10,
            "default_units": "metric",
            "default_language": "zh_cn"
        }
    
    def _get_enabled_tools(self) -> List[str]:
        """获取启用的工具列表"""
        enabled_tools_env = os.getenv("MCP_ENABLED_TOOLS")
        if enabled_tools_env:
            return [tool.strip() for tool in enabled_tools_env.split(",")]
        
        # 默认启用所有工具
        return ["weather_query", "web_search", "calculator"]
    
    def is_tool_enabled(self, tool_name: str) -> bool:
        """检查工具是否启用"""
        return tool_name in self.enabled_tools
    
    def get_server_config(self) -> Dict[str, str]:
        """获取服务器配置"""
        return {
            "name": self.server_name,
            "version": self.server_version,
            "log_level": self.log_level
        }
    
    def get_tool_config(self, tool_name: str) -> Optional[Dict]:
        """获取工具配置"""
        if tool_name == "web_search":
            return self.web_search_config
        elif tool_name == "weather_query":
            return self.weather_config
        return None


# 全局配置实例
mcp_config = MCPConfig()