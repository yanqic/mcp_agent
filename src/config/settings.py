"""项目配置设置"""

from typing import Optional, Dict, Any
from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings
import os
from dotenv import load_dotenv

# 加载环境变量
load_dotenv()


class AIConfig(BaseModel):
    """AI接口配置"""
    
    # 基础配置
    api_url: str = Field(default="https://api.openai.com/v1/chat/completions", description="AI API接口地址")
    api_key: str = Field(description="AI API密钥")
    model: str = Field(default="gpt-3.5-turbo", description="使用的模型名称")
    
    # 请求参数
    temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="温度参数")
    max_tokens: Optional[int] = Field(default=1000, ge=1, description="最大token数")
    top_p: float = Field(default=1.0, ge=0.0, le=1.0, description="top_p参数")
    frequency_penalty: float = Field(default=0.0, ge=-2.0, le=2.0, description="频率惩罚")
    presence_penalty: float = Field(default=0.0, ge=-2.0, le=2.0, description="存在惩罚")
    
    # 请求头配置
    headers: Dict[str, str] = Field(default_factory=dict, description="额外的请求头")
    
    # 超时配置
    timeout: int = Field(default=30, ge=1, description="请求超时时间（秒）")
    max_retries: int = Field(default=3, ge=0, description="最大重试次数")
    retry_delay: int = Field(default=1, ge=0, description="重试延迟（秒）")
    
    def get_headers(self) -> Dict[str, str]:
        """获取完整的请求头"""
        default_headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.api_key}"
        }
        default_headers.update(self.headers)
        return default_headers
    
    def get_request_payload(self, messages: list, **kwargs) -> Dict[str, Any]:
        """构建请求载荷"""
        payload = {
            "model": self.model,
            "messages": messages,
            "temperature": self.temperature,
            "max_tokens": self.max_tokens,
            "top_p": self.top_p,
            "frequency_penalty": self.frequency_penalty,
            "presence_penalty": self.presence_penalty,
        }
        
        # 添加额外参数
        payload.update(kwargs)
        
        # 移除None值
        return {k: v for k, v in payload.items() if v is not None}


class MCPConfig(BaseModel):
    """MCP工具配置"""
    
    # 工具发现和注册
    auto_discover: bool = Field(default=True, description="是否自动发现MCP工具")
    timeout: int = Field(default=10, ge=1, description="工具调用超时时间（秒）")
    max_retries: int = Field(default=3, ge=0, description="工具调用最大重试次数")
    
    # 工具白名单/黑名单
    tool_whitelist: str = Field(default="", description="工具白名单（逗号分隔）")
    tool_blacklist: str = Field(default="", description="工具黑名单（逗号分隔）")
    
    # 工具调用策略
    parallel_calls: bool = Field(default=True, description="是否启用并行工具调用")
    max_parallel: int = Field(default=5, ge=1, description="最大并行调用数")
    
    @property
    def allowed_tools(self) -> Optional[list[str]]:
        """获取允许的工具列表"""
        if not self.tool_whitelist.strip():
            return None
        return [tool.strip() for tool in self.tool_whitelist.split(",") if tool.strip()]
    
    @property
    def blocked_tools(self) -> list[str]:
        """获取禁用的工具列表"""
        if not self.tool_blacklist.strip():
            return []
        return [tool.strip() for tool in self.tool_blacklist.split(",") if tool.strip()]


class WeatherConfig(BaseModel):
    """天气API配置"""
    api_key: str = Field(default="", description="OpenWeather API密钥")
    api_url: str = Field(default="https://api.openweathermap.org/data/2.5", description="天气API地址")
    default_units: str = Field(default="metric", description="默认单位")
    default_lang: str = Field(default="zh_cn", description="默认语言")
    cache_ttl: int = Field(default=300, description="缓存TTL（秒）")


class SearchConfig(BaseModel):
    """搜索配置"""
    engine: str = Field(default="duckduckgo", description="搜索引擎")
    max_results: int = Field(default=5, description="最大结果数")
    timeout: int = Field(default=10, description="搜索超时")
    user_agent: str = Field(default="AI-QA-System/1.0", description="用户代理")


class ServerConfig(BaseModel):
    """服务器配置"""
    host: str = Field(default="0.0.0.0", description="服务器主机")
    port: int = Field(default=8000, ge=1, le=65535, description="服务器端口")
    workers: int = Field(default=1, description="工作进程数")
    reload: bool = Field(default=False, description="自动重载")
    access_log: bool = Field(default=True, description="访问日志")


class SecurityConfig(BaseModel):
    """安全配置"""
    api_secret_key: str = Field(default="", description="API密钥")
    allowed_hosts: str = Field(default="localhost,127.0.0.1", description="允许的主机")
    cors_origins: str = Field(default="http://localhost:3000,http://127.0.0.1:3000", description="CORS源")
    rate_limit_requests: int = Field(default=100, description="速率限制请求数")
    rate_limit_window: int = Field(default=60, description="速率限制窗口")


class Settings(BaseSettings):
    """应用程序设置"""
    
    # 应用基础配置
    app_name: str = Field(default="AI问答系统", description="应用名称")
    app_version: str = Field(default="1.0.0", description="应用版本")
    app_debug: bool = Field(default=False, description="调试模式")
    app_log_level: str = Field(default="INFO", description="日志级别")
    app_log_file: str = Field(default="logs/app.log", description="日志文件")
    app_max_log_size: str = Field(default="10MB", description="最大日志大小")
    app_log_backup_count: int = Field(default=5, description="日志备份数量")
    
    # AI配置
    ai_api_url: str = Field(default="https://api.openai.com/v1", description="AI API地址")
    ai_api_key: str = Field(default="", description="AI API密钥")
    ai_model: str = Field(default="gpt-3.5-turbo", description="AI模型")
    ai_max_tokens: int = Field(default=2000, description="最大token数")
    ai_temperature: float = Field(default=0.7, description="温度参数")
    ai_top_p: float = Field(default=0.9, description="top_p参数")
    ai_timeout: int = Field(default=30, description="AI请求超时")
    ai_max_retries: int = Field(default=3, description="AI最大重试次数")
    ai_retry_delay: int = Field(default=1, description="AI重试延迟")
    
    # MCP配置
    mcp_auto_discover: bool = Field(default=True, description="MCP自动发现")
    mcp_timeout: int = Field(default=10, description="MCP超时")
    mcp_max_retries: int = Field(default=3, description="MCP最大重试")
    mcp_parallel_calls: bool = Field(default=True, description="MCP并行调用")
    mcp_max_parallel: int = Field(default=5, description="MCP最大并行数")
    mcp_tool_whitelist: str = Field(default="", description="MCP工具白名单")
    mcp_tool_blacklist: str = Field(default="", description="MCP工具黑名单")
    
    # 天气配置
    weather_api_key: str = Field(default="", description="天气API密钥")
    weather_api_url: str = Field(default="https://api.openweathermap.org/data/2.5", description="天气API地址")
    weather_default_units: str = Field(default="metric", description="天气默认单位")
    weather_default_lang: str = Field(default="zh_cn", description="天气默认语言")
    weather_cache_ttl: int = Field(default=300, description="天气缓存TTL")
    
    # 搜索配置
    search_engine: str = Field(default="duckduckgo", description="搜索引擎")
    search_max_results: int = Field(default=5, description="搜索最大结果数")
    search_timeout: int = Field(default=10, description="搜索超时")
    search_user_agent: str = Field(default="AI-QA-System/1.0", description="搜索用户代理")
    
    # 服务器配置
    server_host: str = Field(default="0.0.0.0", description="服务器主机")
    server_port: int = Field(default=8000, description="服务器端口")
    server_workers: int = Field(default=1, description="服务器工作进程")
    server_reload: bool = Field(default=False, description="服务器自动重载")
    server_access_log: bool = Field(default=True, description="服务器访问日志")
    
    # 数据存储配置
    data_dir: str = Field(default="data", description="数据目录")
    conversation_history_ttl: int = Field(default=86400, description="对话历史TTL")
    session_ttl: int = Field(default=3600, description="会话TTL")
    cache_ttl: int = Field(default=300, description="缓存TTL")
    max_conversation_length: int = Field(default=50, description="最大对话长度")
    max_message_length: int = Field(default=4000, description="最大消息长度")
    
    # 安全配置
    api_secret_key: str = Field(default="", description="API密钥")
    allowed_hosts: str = Field(default="localhost,127.0.0.1", description="允许的主机")
    cors_origins: str = Field(default="http://localhost:3000,http://127.0.0.1:3000", description="CORS源")
    rate_limit_requests: int = Field(default=100, description="速率限制请求数")
    rate_limit_window: int = Field(default=60, description="速率限制窗口")
    
    # 性能配置
    max_concurrent_requests: int = Field(default=10, description="最大并发请求")
    request_timeout: int = Field(default=60, description="请求超时")
    connection_pool_size: int = Field(default=10, description="连接池大小")
    connection_timeout: int = Field(default=5, description="连接超时")
    read_timeout: int = Field(default=30, description="读取超时")
    
    # 开发配置
    development_mode: bool = Field(default=False, description="开发模式")
    debug_tools: bool = Field(default=False, description="调试工具")
    profiling_enabled: bool = Field(default=False, description="性能分析")
    metrics_enabled: bool = Field(default=False, description="指标收集")
    health_check_enabled: bool = Field(default=True, description="健康检查")
    health_check_interval: int = Field(default=30, description="健康检查间隔")
    
    @property
    def ai_config(self) -> AIConfig:
        """获取AI配置"""
        return AIConfig(
            api_url=self.ai_api_url,
            api_key=self.ai_api_key,
            model=self.ai_model,
            max_tokens=self.ai_max_tokens,
            temperature=self.ai_temperature,
            top_p=self.ai_top_p,
            timeout=self.ai_timeout,
            max_retries=self.ai_max_retries,
            retry_delay=self.ai_retry_delay
        )
    
    @property
    def mcp_config(self) -> MCPConfig:
        """获取MCP配置"""
        return MCPConfig(
            auto_discover=self.mcp_auto_discover,
            timeout=self.mcp_timeout,
            max_retries=self.mcp_max_retries,
            parallel_calls=self.mcp_parallel_calls,
            max_parallel=self.mcp_max_parallel,
            tool_whitelist=self.mcp_tool_whitelist,
            tool_blacklist=self.mcp_tool_blacklist
        )
    
    @property
    def weather_config(self) -> WeatherConfig:
        """获取天气配置"""
        return WeatherConfig(
            api_key=self.weather_api_key,
            api_url=self.weather_api_url,
            default_units=self.weather_default_units,
            default_lang=self.weather_default_lang,
            cache_ttl=self.weather_cache_ttl
        )
    
    @property
    def search_config(self) -> SearchConfig:
        """获取搜索配置"""
        return SearchConfig(
            engine=self.search_engine,
            max_results=self.search_max_results,
            timeout=self.search_timeout,
            user_agent=self.search_user_agent
        )
    
    @property
    def server_config(self) -> ServerConfig:
        """获取服务器配置"""
        return ServerConfig(
            host=self.server_host,
            port=self.server_port,
            workers=self.server_workers,
            reload=self.server_reload,
            access_log=self.server_access_log
        )
    
    @property
    def security_config(self) -> SecurityConfig:
        """获取安全配置"""
        return SecurityConfig(
            api_secret_key=self.api_secret_key,
            allowed_hosts=self.allowed_hosts,
            cors_origins=self.cors_origins,
            rate_limit_requests=self.rate_limit_requests,
            rate_limit_window=self.rate_limit_window
        )
    
    class Config:
        env_file = ".env"
        env_nested_delimiter = "__"
        case_sensitive = False
        extra = "ignore"  # 忽略额外字段


# 全局设置实例
settings = Settings()