"""AI问答项目主入口"""

import asyncio
import logging
import sys
from typing import Optional
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from src.config.settings import settings
from src.ai.client import AIClient
from src.chat.service import ChatService
from src.chat.handlers import HandlerFactory
from src.chat.models import ChatRequest, ChatType
from src.mcp_server.manager import MCPManager
from src.graph.workflow import workflow_manager

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('ai_chat.log')
    ]
)

logger = logging.getLogger(__name__)


class AIQAApplication:
    """AI问答应用"""
    
    def __init__(self):
        self.ai_client: Optional[AIClient] = None
        self.chat_service: Optional[ChatService] = None
        self.message_handler = None
        self.stream_handler = None
        self.conversation_handler = None
        self._initialized = False
    
    async def initialize(self):
        """初始化应用"""
        try:
            logger.info("Initializing AI QA Application...")
            
            # 初始化AI客户端
            self.ai_client = AIClient(settings.ai_config)
            
            # 测试AI连接
            if not await self.ai_client.test_connection():
                raise RuntimeError("Failed to connect to AI service")
            
            # 初始化MCP工具管理器
            self.mcp_manager = MCPManager()
            
            # 初始化MCP工具
            await self._initialize_mcp_tools()
            
            # 初始化聊天服务
            self.chat_service = ChatService(self.ai_client)
            
            # 初始化处理器
            self.message_handler = HandlerFactory.create_handler("message", self.chat_service)
            self.stream_handler = HandlerFactory.create_handler("stream", self.chat_service)
            self.conversation_handler = HandlerFactory.create_handler("conversation", self.chat_service)
            
            # 测试服务
            service_status = await self.chat_service.test_service()
            if service_status.get("service_status") != "healthy":
                logger.warning(f"Service status: {service_status}")
            
            self._initialized = True
            logger.info("AI QA Application initialized successfully")
            
        except Exception as e:
            logger.error(f"Failed to initialize application: {e}")
            raise
    
    async def _initialize_mcp_tools(self):
        """初始化MCP工具"""
        try:
            # 注册内置工具到全局MCP管理器
            from src.mcp_server.tools import WeatherTool, WebSearchTool, CalculatorTool
            from src.mcp_server.manager import mcp_manager
            
            weather_tool = WeatherTool()
            web_search_tool = WebSearchTool()
            calculator_tool = CalculatorTool()
            
            mcp_manager.register_tool(weather_tool)
            mcp_manager.register_tool(web_search_tool)
            mcp_manager.register_tool(calculator_tool)
            
            # 同时注册到实例管理器（保持兼容性）
            self.mcp_manager.register_tool(weather_tool)
            self.mcp_manager.register_tool(web_search_tool)
            self.mcp_manager.register_tool(calculator_tool)
            
            logger.info(f"Registered {len(mcp_manager.list_tools())} MCP tools to global manager")
            logger.info(f"Registered {len(self.mcp_manager.list_tools())} MCP tools to instance manager")
            
        except Exception as e:
            logger.error(f"Failed to initialize MCP tools: {e}")
            raise
    
    async def chat(self, message: str, conversation_id: Optional[str] = None, **kwargs) -> str:
        """简单聊天接口"""
        if not self._initialized:
            await self.initialize()
        
        try:
            request = ChatRequest(
                message=message,
                conversation_id=conversation_id,
                chat_type=ChatType.TOOL_ENHANCED,
                **kwargs
            )
            
            response = await self.message_handler.handle(request)
            return response.message
        
        except Exception as e:
            logger.error(f"Chat failed: {e}")
            return f"抱歉，处理您的请求时发生错误: {str(e)}"
    
    async def chat_stream(self, message: str, conversation_id: Optional[str] = None, **kwargs):
        """流式聊天接口"""
        if not self._initialized:
            await self.initialize()
        
        try:
            request = ChatRequest(
                message=message,
                conversation_id=conversation_id,
                chat_type=ChatType.TOOL_ENHANCED,
                stream=True,
                **kwargs
            )
            
            async for chunk in self.stream_handler.handle(request):
                yield chunk
        
        except Exception as e:
            logger.error(f"Stream chat failed: {e}")
            from src.chat.models import StreamChunk
            yield StreamChunk(
                chunk_id="error",
                conversation_id=conversation_id or "unknown",
                content=f"处理请求时发生错误: {str(e)}",
                chunk_type="error"
            )
    
    async def start_conversation(self, user_id: Optional[str] = None) -> str:
        """开始新对话"""
        if not self._initialized:
            await self.initialize()
        
        return await self.conversation_handler.start_conversation(user_id=user_id)
    
    async def continue_conversation(self, conversation_id: str, message: str, **kwargs) -> str:
        """继续对话"""
        if not self._initialized:
            await self.initialize()
        
        try:
            response = await self.conversation_handler.continue_conversation(
                conversation_id, message, **kwargs
            )
            return response.message
        
        except Exception as e:
            logger.error(f"Continue conversation failed: {e}")
            return f"抱歉，处理您的请求时发生错误: {str(e)}"
    
    def get_available_tools(self) -> list:
        """获取可用工具列表"""
        if not self._initialized:
            return []
        
        tools = []
        tool_names = self.mcp_manager.list_tools()
        
        for tool_name in tool_names:
            tool_info = self.mcp_manager.get_tool_info(tool_name)
            if tool_info:
                tools.append({
                    "name": tool_info["name"],
                    "description": tool_info["description"]
                })
            else:
                # 如果无法获取详细信息，使用基本信息
                tools.append({
                    "name": tool_name,
                    "description": "工具描述不可用"
                })
        
        return tools
    
    def get_service_status(self) -> dict:
        """获取服务状态"""
        if not self.chat_service:
            return {"status": "not_initialized"}
        
        return {
            "initialized": self._initialized,
            "ai_client": self.ai_client is not None,
            "chat_service": self.chat_service is not None,
            "mcp_tools": self.mcp_manager.list_tools() if self._initialized else [],
            "active_sessions": len(self.chat_service.sessions) if self.chat_service else 0
        }
    
    async def close(self):
        """关闭应用"""
        try:
            if self.chat_service:
                await self.chat_service.close()
            
            if self.ai_client:
                await self.ai_client.close()
            
            await workflow_manager.close_all()
            
            logger.info("AI QA Application closed successfully")
        
        except Exception as e:
            logger.error(f"Error closing application: {e}")


# 全局应用实例
app = AIQAApplication()


async def main():
    """主函数 - 命令行交互模式"""
    try:
        # 初始化应用
        await app.initialize()
        
        print("\n=== AI问答系统 ===")
        print("输入 'quit' 或 'exit' 退出")
        print("输入 'tools' 查看可用工具")
        print("输入 'status' 查看系统状态")
        print("输入 'new' 开始新对话")
        print("=" * 50)
        
        conversation_id = None
        
        while True:
            try:
                user_input = input("\n您: ").strip()
                
                if user_input.lower() in ['quit', 'exit', '退出']:
                    print("再见！")
                    break
                
                elif user_input.lower() == 'tools':
                    tools = app.get_available_tools()
                    print("\n可用工具:")
                    for tool in tools:
                        print(f"- {tool['name']}: {tool['description']}")
                    continue
                
                elif user_input.lower() == 'status':
                    status = app.get_service_status()
                    print("\n系统状态:")
                    for key, value in status.items():
                        print(f"- {key}: {value}")
                    continue
                
                elif user_input.lower() == 'new':
                    conversation_id = await app.start_conversation()
                    print(f"\n开始新对话: {conversation_id}")
                    continue
                
                elif not user_input:
                    continue
                
                # 处理用户消息
                print("\nAI: ", end="", flush=True)
                
                if conversation_id:
                    response = await app.continue_conversation(conversation_id, user_input)
                else:
                    response = await app.chat(user_input)
                
                print(response)
            
            except KeyboardInterrupt:
                print("\n\n收到中断信号，正在退出...")
                break
            
            except Exception as e:
                print(f"\n处理消息时发生错误: {e}")
                logger.error(f"Message processing error: {e}")
    
    except Exception as e:
        print(f"应用启动失败: {e}")
        logger.error(f"Application startup failed: {e}")
    
    finally:
        await app.close()


async def demo():
    """演示函数"""
    try:
        # 初始化应用
        await app.initialize()
        
        print("\n=== AI问答系统演示 ===")
        
        # 测试普通对话
        print("\n1. 测试普通对话:")
        response = await app.chat("你好，请介绍一下你自己")
        print(f"AI: {response}")
        
        # 测试工具调用
        print("\n2. 测试天气查询工具:")
        response = await app.chat("今天北京的天气怎么样？")
        print(f"AI: {response}")
        
        # 测试计算工具
        print("\n3. 测试计算工具:")
        response = await app.chat("帮我计算 15 * 23 + 45")
        print(f"AI: {response}")
        
        # 测试对话管理
        print("\n4. 测试对话管理:")
        conv_id = await app.start_conversation()
        print(f"开始新对话: {conv_id}")
        
        response1 = await app.continue_conversation(conv_id, "我想了解人工智能")
        print(f"AI: {response1}")
        
        response2 = await app.continue_conversation(conv_id, "能详细说说机器学习吗？")
        print(f"AI: {response2}")
        
        # 测试流式对话
        print("\n5. 测试流式对话:")
        print("AI (流式): ", end="", flush=True)
        async for chunk in app.chat_stream("请用一段话介绍深度学习的发展历程"):
            if chunk.chunk_type == "text":
                print(chunk.content, end="", flush=True)
        print()
        
        # 显示系统状态
        print("\n6. 系统状态:")
        status = app.get_service_status()
        for key, value in status.items():
            print(f"- {key}: {value}")
        
        print("\n演示完成！")
    
    except Exception as e:
        print(f"演示失败: {e}")
        logger.error(f"Demo failed: {e}")
    
    finally:
        await app.close()


if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="AI问答系统")
    parser.add_argument("--demo", action="store_true", help="运行演示模式")
    parser.add_argument("--config", type=str, help="配置文件路径")
    
    args = parser.parse_args()
    
    # 如果指定了配置文件，更新设置
    if args.config:
        # 这里可以添加配置文件加载逻辑
        logger.info(f"Using config file: {args.config}")
    
    # 运行应用
    if args.demo:
        asyncio.run(demo())
    else:
        asyncio.run(main())