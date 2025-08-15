"""MCP工具管理器"""

from typing import Dict, List, Optional, Any, Type
import asyncio
import logging
from concurrent.futures import ThreadPoolExecutor

from .base import BaseMCPTool, ToolResult
from ..config.settings import settings

logger = logging.getLogger(__name__)


class MCPManager:
    """MCP工具管理器"""
    
    def __init__(self):
        self._tools: Dict[str, BaseMCPTool] = {}
        self._executor = ThreadPoolExecutor(max_workers=4)  # 默认4个并发
        self._config = settings.mcp_config
    
    def register_tool(self, tool: BaseMCPTool) -> None:
        """注册工具"""
        if self._is_tool_allowed(tool.name):
            self._tools[tool.name] = tool
            logger.info(f"Registered MCP tool: {tool.name}")
        else:
            logger.warning(f"Tool '{tool.name}' is not allowed or is blocked")
    
    def register_tool_class(self, tool_class: Type[BaseMCPTool], *args, **kwargs) -> None:
        """注册工具类"""
        try:
            tool = tool_class(*args, **kwargs)
            self.register_tool(tool)
        except Exception as e:
            logger.error(f"Failed to register tool class {tool_class.__name__}: {e}")
    
    def unregister_tool(self, tool_name: str) -> bool:
        """注销工具"""
        if tool_name in self._tools:
            del self._tools[tool_name]
            logger.info(f"Unregistered MCP tool: {tool_name}")
            return True
        return False
    
    def get_tool(self, tool_name: str) -> Optional[BaseMCPTool]:
        """获取工具"""
        return self._tools.get(tool_name)
    
    def list_tools(self) -> List[str]:
        """列出所有工具名称"""
        return list(self._tools.keys())
    
    def get_tools_schema(self) -> List[Dict[str, Any]]:
        """获取所有工具的模式"""
        return [tool.get_schema() for tool in self._tools.values()]
    
    def _is_tool_allowed(self, tool_name: str) -> bool:
        """检查工具是否被允许"""
        # 暂时允许所有工具
        return True
    
    async def execute_tool(self, tool_name: str, **kwargs) -> ToolResult:
        """执行单个工具"""
        logger.info(f"开始执行工具 - 工具名: {tool_name}, 参数: {kwargs}")
        
        tool = self.get_tool(tool_name)
        if not tool:
            logger.error(f"工具未找到 - 工具名: {tool_name}")
            return ToolResult(
                success=False,
                error=f"Tool '{tool_name}' not found"
            )
        
        try:
            result = await tool.safe_execute(
                timeout=self._config.timeout,
                **kwargs
            )
            
            if result.success:
                logger.info(f"工具执行成功 - 工具名: {tool_name}")
            else:
                logger.warning(f"工具执行失败 - 工具名: {tool_name}, 错误: {result.error}")
            
            return result
        except Exception as e:
            logger.error(f"工具执行异常 - 工具名: {tool_name}, 错误: {e}")
            return ToolResult(
                success=False,
                error=f"Tool execution failed: {str(e)}"
            )
    
    async def execute_tools_parallel(self, tool_calls: List[Dict[str, Any]]) -> List[ToolResult]:
        """并行执行多个工具"""
        tool_names = [call.get('name', 'unknown') for call in tool_calls]
        logger.info(f"开始执行多个工具 - 工具数量: {len(tool_calls)}, 工具列表: {tool_names}, 并行模式: {self._config.parallel_calls}")
        
        if not self._config.parallel_calls:
            # 串行执行
            logger.info("使用串行执行模式")
            results = []
            for call in tool_calls:
                result = await self.execute_tool(
                    call.get('name', ''),
                    **call.get('parameters', {})
                )
                results.append(result)
            
            successful_count = sum(1 for r in results if r.success)
            logger.info(f"串行执行完成 - 成功: {successful_count}/{len(results)}")
            return results
        
        # 并行执行
        logger.info("使用并行执行模式")
        tasks = []
        for call in tool_calls:
            task = self.execute_tool(
                call.get('name', ''),
                **call.get('parameters', {})
            )
            tasks.append(task)
        
        # 限制并发数
        if len(tasks) > self._config.max_parallel:
            # 分批执行
            logger.info(f"任务数量({len(tasks)})超过最大并行数({self._config.max_parallel})，使用分批执行")
            results = []
            batch_count = (len(tasks) + self._config.max_parallel - 1) // self._config.max_parallel
            
            for i in range(0, len(tasks), self._config.max_parallel):
                batch_num = i // self._config.max_parallel + 1
                batch = tasks[i:i + self._config.max_parallel]
                logger.info(f"执行第{batch_num}/{batch_count}批任务，包含{len(batch)}个工具")
                
                batch_results = await asyncio.gather(*batch, return_exceptions=True)
                
                # 处理异常
                for j, result in enumerate(batch_results):
                    if isinstance(result, Exception):
                        results.append(ToolResult(
                            success=False,
                            error=f"Tool execution failed: {str(result)}"
                        ))
                    else:
                        results.append(result)
            
            successful_count = sum(1 for r in results if r.success)
            logger.info(f"分批并行执行完成 - 成功: {successful_count}/{len(results)}")
            return results
        else:
            # 直接并行执行
            logger.info(f"直接并行执行{len(tasks)}个任务")
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # 处理异常
            processed_results = []
            for result in results:
                if isinstance(result, Exception):
                    processed_results.append(ToolResult(
                        success=False,
                        error=f"Tool execution failed: {str(result)}"
                    ))
                else:
                    processed_results.append(result)
            
            successful_count = sum(1 for r in processed_results if r.success)
            logger.info(f"直接并行执行完成 - 成功: {successful_count}/{len(processed_results)}")
            return processed_results
    
    async def execute_with_retry(self, tool_name: str, max_retries: Optional[int] = None, **kwargs) -> ToolResult:
        """带重试的工具执行"""
        if max_retries is None:
            max_retries = self._config.max_retries
        
        last_error = None
        
        for attempt in range(max_retries + 1):
            try:
                result = await self.execute_tool(tool_name, **kwargs)
                
                if result.success:
                    if attempt > 0:
                        logger.info(f"Tool '{tool_name}' succeeded on attempt {attempt + 1}")
                    return result
                
                last_error = result.error
                
                if attempt < max_retries:
                    wait_time = 2 ** attempt  # 指数退避
                    logger.warning(
                        f"Tool '{tool_name}' failed on attempt {attempt + 1}, "
                        f"retrying in {wait_time} seconds: {result.error}"
                    )
                    await asyncio.sleep(wait_time)
                
            except Exception as e:
                last_error = str(e)
                if attempt < max_retries:
                    wait_time = 2 ** attempt
                    logger.warning(
                        f"Tool '{tool_name}' failed on attempt {attempt + 1}, "
                        f"retrying in {wait_time} seconds: {e}"
                    )
                    await asyncio.sleep(wait_time)
        
        return ToolResult(
            success=False,
            error=f"Tool '{tool_name}' failed after {max_retries + 1} attempts. Last error: {last_error}"
        )
    
    def get_tool_info(self, tool_name: str) -> Optional[Dict[str, Any]]:
        """获取工具信息"""
        tool = self.get_tool(tool_name)
        if not tool:
            return None
        
        return {
            "name": tool.name,
            "description": tool.description,
            "parameters": [param.dict() for param in tool.get_parameters()],
            "schema": tool.get_schema()
        }
    
    def get_manager_status(self) -> Dict[str, Any]:
        """获取管理器状态"""
        return {
            "total_tools": len(self._tools),
            "tools": list(self._tools.keys()),
            "config": {
                "auto_discover": self._config.auto_discover,
            "tool_timeout": self._config.timeout,
            "max_retries": self._config.max_retries,
            "enable_parallel_calls": self._config.parallel_calls,
            "max_parallel_calls": self._config.max_parallel,
            "allowed_tools": self._config.tool_whitelist,
            "blocked_tools": self._config.tool_blacklist
            }
        }
    
    def __del__(self):
        """清理资源"""
        if hasattr(self, '_executor'):
            self._executor.shutdown(wait=False)


# 全局MCP管理器实例
mcp_manager = MCPManager()