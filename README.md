# AI问答系统

一个基于Python、LangChain和LangGraph的智能问答系统，支持自动判断并调用MCP工具（如天气查询、网页搜索等），提供灵活的AI接口配置。

## 功能特性

- 🤖 **智能对话**: 基于LangGraph的AI决策流程，自动判断是否需要调用工具
- 🔧 **MCP工具集成**: 支持多种MCP工具，包括天气查询、网页搜索、计算器等
- ⚙️ **灵活配置**: 支持自定义AI接口（OpenAI兼容），可配置URL、API Key等
- 💬 **多种交互模式**: 支持普通对话、流式对话、批量处理等
- 📊 **会话管理**: 完整的对话历史管理和上下文处理
- 🚀 **高性能**: 异步处理，支持并发调用和缓存

## 技术栈

- **Python 3.8+**
- **LangChain**: AI应用开发框架
- **LangGraph**: 工作流编排
- **FastAPI**: Web API框架（可选）
- **Pydantic**: 数据验证
- **AsyncIO**: 异步编程

## 快速开始

### 1. 安装依赖

```bash
# 克隆项目
git clone <repository-url>
cd ai-qa-system

# 安装依赖
pip install -r requirements.txt
```

### 2. 配置环境

```bash
# 复制配置文件
cp .env.example .env

# 编辑配置文件，填入你的API配置
vim .env
```

主要配置项：
```env
# AI接口配置
AI_API_URL="https://api.openai.com/v1"
AI_API_KEY="your-api-key-here"
AI_MODEL="gpt-3.5-turbo"

# 应用配置
APP_DEBUG=false
APP_LOG_LEVEL="INFO"
```

### 3. 运行系统

```bash
# 命令行交互模式
python src/main.py

# 演示模式
python src/main.py --demo
```

## 使用示例

### 命令行交互

```bash
$ python src/main.py

=== AI问答系统 ===
输入 'quit' 或 'exit' 退出
输入 'tools' 查看可用工具
输入 'status' 查看系统状态
输入 'new' 开始新对话
==================================================

您: 今天北京的天气怎么样？

AI: 根据查询结果，今天北京的天气是晴天，温度25°C，湿度60%，风速5km/h。

您: 帮我计算 15 * 23 + 45

AI: 计算结果：15 × 23 + 45 = 345 + 45 = 390
```

### 编程接口

```python
import asyncio
from src.main import app

async def example():
    # 初始化应用
    await app.initialize()
    
    # 普通对话
    response = await app.chat("你好，请介绍一下你自己")
    print(f"AI: {response}")
    
    # 工具增强对话
    response = await app.chat("今天上海的天气如何？")
    print(f"AI: {response}")
    
    # 流式对话
    print("AI (流式): ", end="")
    async for chunk in app.chat_stream("请介绍一下人工智能的发展历程"):
        if chunk.chunk_type == "text":
            print(chunk.content, end="", flush=True)
    print()
    
    # 对话管理
    conv_id = await app.start_conversation()
    response1 = await app.continue_conversation(conv_id, "我想学习编程")
    response2 = await app.continue_conversation(conv_id, "推荐一些Python资源")
    
    # 关闭应用
    await app.close()

# 运行示例
asyncio.run(example())
```

## 项目结构

```
ai-qa-system/
├── src/
│   ├── __init__.py
│   ├── main.py                 # 主入口文件
│   ├── config/                 # 配置模块
│   │   ├── __init__.py
│   │   └── settings.py         # 配置管理
│   ├── ai/                     # AI接口模块
│   │   ├── __init__.py
│   │   ├── client.py           # AI客户端
│   │   └── models.py           # 数据模型
│   ├── mcp_server/             # MCP工具模块
│   │   ├── __init__.py
│   │   ├── base.py             # 基础工具类
│   │   ├── manager.py          # 工具管理器
│   │   ├── tools.py            # 内置工具
│   │   ├── mcp_client.py       # MCP客户端
│   │   └── mcp_server.py       # MCP服务器
│   ├── graph/                  # LangGraph工作流
│   │   ├── __init__.py
│   │   ├── nodes.py            # 工作流节点
│   │   └── workflow.py         # 工作流管理
│   └── chat/                   # 聊天服务
│       ├── __init__.py
│       ├── models.py           # 聊天数据模型
│       ├── service.py          # 聊天服务
│       └── handlers.py         # 消息处理器
├── requirements.txt            # 依赖列表
├── .env.example               # 配置文件示例
└── README.md                  # 项目说明
```

## 核心组件

### 1. AI接口模块 (`src/ai/`)

提供与OpenAI兼容的AI接口调用功能：

- **AIClient**: AI客户端，支持聊天补全和流式响应
- **配置灵活**: 支持自定义API URL、密钥、模型参数
- **错误处理**: 完善的错误处理和重试机制

### 2. MCP工具模块 (`src/mcp_server/`)

管理和调用各种MCP工具：

- **BaseMCPTool**: 工具基类，定义标准接口
- **MCPManager**: 工具管理器，支持注册、调用、并发执行
- **内置工具**: 天气查询、网页搜索、计算器等

### 3. LangGraph工作流 (`src/graph/`)

基于LangGraph的智能决策流程：

- **AnalyzeNode**: 分析用户输入，判断是否需要工具
- **ToolCallNode**: 执行工具调用
- **ResponseNode**: 生成最终回复
- **ChatWorkflow**: 工作流管理器

### 4. 聊天服务 (`src/chat/`)

完整的聊天服务实现：

- **ChatService**: 核心聊天服务
- **多种处理器**: 消息、流式、批量、对话、上下文处理
- **会话管理**: 对话历史、用户会话、统计信息

## 配置说明

### AI接口配置

```python
# 支持多种AI服务
configs = {
    # OpenAI
    "openai": {
        "api_url": "https://api.openai.com/v1",
        "api_key": "sk-...",
        "model": "gpt-3.5-turbo"
    },
    
    # Azure OpenAI
    "azure": {
        "api_url": "https://your-resource.openai.azure.com/",
        "api_key": "your-key",
        "model": "gpt-35-turbo"
    },
    
    # 自定义服务
    "custom": {
        "api_url": "http://localhost:8000/v1",
        "api_key": "local-key",
        "model": "custom-model"
    }
}
```

### MCP工具配置

```python
# 工具管理配置
mcp_config = {
    "auto_discover": True,          # 自动发现工具
    "timeout": 10,                  # 工具调用超时
    "max_retries": 3,              # 最大重试次数
    "parallel_calls": True,         # 支持并行调用
    "max_parallel": 5,             # 最大并行数
    "tool_whitelist": [],          # 工具白名单
    "tool_blacklist": []           # 工具黑名单
}
```

## 扩展开发

### 添加自定义MCP工具

```python
from src.mcp_server.base import BaseMCPTool, ToolParameter, ToolResult

class CustomTool(BaseMCPTool):
    def __init__(self):
        super().__init__()
        self.name = "custom_tool"
        self.description = "自定义工具描述"
        self.parameters = [
            ToolParameter(
                name="param1",
                type="string",
                description="参数1描述",
                required=True
            )
        ]
    
    async def execute(self, **kwargs) -> ToolResult:
        # 实现工具逻辑
        param1 = kwargs.get("param1")
        result = f"处理结果: {param1}"
        
        return ToolResult(
            success=True,
            result=result,
            metadata={"tool": self.name}
        )

# 注册工具
from src.mcp_server.manager import mcp_manager
mcp_manager.register_tool("custom", CustomTool())
```

### 自定义工作流节点

```python
from src.graph.nodes import BaseNode, NodeResult, NodeType

class CustomNode(BaseNode):
    async def execute(self, state) -> NodeResult:
        # 实现节点逻辑
        # ...
        
        return NodeResult(
            success=True,
            next_node=NodeType.RESPONSE,
            data={"custom_data": "value"}
        )
```

## API文档

### 主要类和方法

#### AIQAApplication

```python
class AIQAApplication:
    async def initialize()                              # 初始化应用
    async def chat(message, conversation_id=None)      # 普通聊天
    async def chat_stream(message, conversation_id=None) # 流式聊天
    async def start_conversation(user_id=None)         # 开始对话
    async def continue_conversation(conv_id, message)   # 继续对话
    def get_available_tools()                          # 获取可用工具
    def get_service_status()                           # 获取服务状态
    async def close()                                  # 关闭应用
```

#### ChatService

```python
class ChatService:
    async def chat(request: ChatRequest)               # 处理聊天请求
    async def chat_stream(request: ChatRequest)        # 流式聊天
    def get_conversation_history(conversation_id)      # 获取对话历史
    def clear_conversation(conversation_id)            # 清空对话
    def get_stats()                                    # 获取统计信息
    def list_available_tools()                         # 列出可用工具
```

## 常见问题

### Q: 如何更换AI服务提供商？

A: 修改 `.env` 文件中的 `AI_API_URL` 和 `AI_API_KEY`，确保API兼容OpenAI格式。

### Q: 如何添加新的MCP工具？

A: 继承 `BaseMCPTool` 类，实现 `execute` 方法，然后使用 `mcp_manager.register_tool()` 注册。

### Q: 如何自定义工作流？

A: 修改 `src/graph/workflow.py` 中的工作流定义，或创建新的节点类。

### Q: 系统支持哪些AI模型？

A: 支持所有OpenAI兼容的API，包括GPT-3.5、GPT-4、Claude、本地模型等。

## 许可证

MIT License

## 贡献

欢迎提交Issue和Pull Request！

## 更新日志

### v1.0.0
- 初始版本发布
- 支持基本的AI问答功能
- 集成MCP工具系统
- 实现LangGraph工作流
- 提供多种交互模式