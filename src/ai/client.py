"""AI接口客户端"""

import aiohttp
import asyncio
import json
import time
import uuid
from typing import List, Optional, Dict, Any, AsyncGenerator
import logging

from .models import (
    ChatMessage, ChatResponse, ChatRequest, ToolDefinition,
    Choice, Usage, StreamResponse, StreamChoice
)
from ..config import AIConfig

logger = logging.getLogger(__name__)


class AIClientError(Exception):
    """AI客户端异常"""
    pass


class AIClient:
    """AI接口客户端"""
    
    def __init__(self, config: AIConfig):
        self.config = config
        self._session: Optional[aiohttp.ClientSession] = None
    
    async def _get_session(self) -> aiohttp.ClientSession:
        """获取HTTP会话"""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.config.timeout)
            self._session = aiohttp.ClientSession(
                timeout=timeout,
                headers=self.config.get_headers()
            )
        return self._session
    
    async def close(self):
        """关闭客户端"""
        if self._session and not self._session.closed:
            await self._session.close()
    
    async def chat_completion(
        self,
        messages: List[ChatMessage],
        tools: Optional[List[ToolDefinition]] = None,
        tool_choice: Optional[str] = None,
        stream: bool = False,
        **kwargs
    ) -> ChatResponse:
        """聊天补全"""
        
        # 构建请求
        request = ChatRequest(
            messages=messages,
            model=self.config.model,
            temperature=kwargs.get('temperature', self.config.temperature),
            max_tokens=kwargs.get('max_tokens', self.config.max_tokens),
            top_p=kwargs.get('top_p', self.config.top_p),
            frequency_penalty=kwargs.get('frequency_penalty', self.config.frequency_penalty),
            presence_penalty=kwargs.get('presence_penalty', self.config.presence_penalty),
            tools=tools,
            tool_choice=tool_choice,
            stream=stream
        )
        
        if stream:
            raise AIClientError("Streaming not supported in this method, use chat_completion_stream instead")
        
        return await self._make_request(request)
    
    async def chat_completion_stream(
        self,
        messages: List[ChatMessage],
        tools: Optional[List[ToolDefinition]] = None,
        tool_choice: Optional[str] = None,
        **kwargs
    ) -> AsyncGenerator[StreamResponse, None]:
        """流式聊天补全"""
        
        # 构建请求
        request = ChatRequest(
            messages=messages,
            model=self.config.model,
            temperature=kwargs.get('temperature', self.config.temperature),
            max_tokens=kwargs.get('max_tokens', self.config.max_tokens),
            top_p=kwargs.get('top_p', self.config.top_p),
            frequency_penalty=kwargs.get('frequency_penalty', self.config.frequency_penalty),
            presence_penalty=kwargs.get('presence_penalty', self.config.presence_penalty),
            tools=tools,
            tool_choice=tool_choice,
            stream=True
        )
        
        async for chunk in self._make_stream_request(request):
            yield chunk
    
    async def _make_request(self, request: ChatRequest) -> ChatResponse:
        """发送请求"""
        session = await self._get_session()
        
        try:
            payload = request.to_dict()
            
            logger.debug(f"Sending request to {self.config.api_url}")
            logger.debug(f"Payload: {json.dumps(payload, indent=2, ensure_ascii=False)}")
            
            async with session.post(
                self.config.api_url,
                json=payload
            ) as response:
                
                if response.status == 200:
                    data = await response.json()
                    return self._parse_response(data)
                else:
                    error_text = await response.text()
                    logger.error(f"API request failed with status {response.status}: {error_text}")
                    
                    try:
                        error_data = json.loads(error_text)
                        error_message = error_data.get('error', {}).get('message', error_text)
                    except json.JSONDecodeError:
                        error_message = error_text
                    
                    raise AIClientError(f"API request failed: {error_message}")
        
        except aiohttp.ClientError as e:
            logger.error(f"HTTP client error: {e}")
            raise AIClientError(f"HTTP client error: {str(e)}")
        except asyncio.TimeoutError:
            logger.error("Request timeout")
            raise AIClientError("Request timeout")
        except Exception as e:
            logger.error(f"Unexpected error: {e}")
            raise AIClientError(f"Unexpected error: {str(e)}")
    
    async def _make_stream_request(self, request: ChatRequest) -> AsyncGenerator[StreamResponse, None]:
        """发送流式请求"""
        session = await self._get_session()
        
        try:
            payload = request.to_dict()
            
            logger.debug(f"Sending stream request to {self.config.api_url}")
            
            async with session.post(
                self.config.api_url,
                json=payload
            ) as response:
                
                if response.status != 200:
                    error_text = await response.text()
                    logger.error(f"Stream API request failed with status {response.status}: {error_text}")
                    raise AIClientError(f"Stream API request failed: {error_text}")
                
                async for line in response.content:
                    line = line.decode('utf-8').strip()
                    
                    if line.startswith('data: '):
                        data_str = line[6:]  # 移除 'data: ' 前缀
                        
                        if data_str == '[DONE]':
                            break
                        
                        try:
                            data = json.loads(data_str)
                            yield self._parse_stream_response(data)
                        except json.JSONDecodeError:
                            logger.warning(f"Failed to parse stream data: {data_str}")
                            continue
        
        except aiohttp.ClientError as e:
            logger.error(f"HTTP client error in stream: {e}")
            raise AIClientError(f"HTTP client error: {str(e)}")
        except asyncio.TimeoutError:
            logger.error("Stream request timeout")
            raise AIClientError("Stream request timeout")
        except Exception as e:
            logger.error(f"Unexpected error in stream: {e}")
            raise AIClientError(f"Unexpected error: {str(e)}")
    
    def _parse_response(self, data: Dict[str, Any]) -> ChatResponse:
        """解析响应数据"""
        try:
            # 解析choices
            choices = []
            for choice_data in data.get('choices', []):
                message_data = choice_data.get('message', {})
                
                # 解析工具调用
                tool_calls = None
                if 'tool_calls' in message_data:
                    from .models import ToolCall
                    tool_calls = [
                        ToolCall(**tool_call)
                        for tool_call in message_data['tool_calls']
                    ]
                else:
                    # 尝试从文本内容中解析工具调用
                    content = message_data.get('content', '')
                    if content:
                        tool_calls = self._parse_text_tool_calls(content)
                
                message = ChatMessage(
                    role=message_data.get('role', 'assistant'),
                    content=message_data.get('content'),
                    tool_calls=tool_calls
                )
                
                choice = Choice(
                    index=choice_data.get('index', 0),
                    message=message,
                    finish_reason=choice_data.get('finish_reason')
                )
                choices.append(choice)
            
            # 解析usage
            usage = None
            if 'usage' in data:
                usage_data = data['usage']
                usage = Usage(
                    prompt_tokens=usage_data.get('prompt_tokens', 0),
                    completion_tokens=usage_data.get('completion_tokens', 0),
                    total_tokens=usage_data.get('total_tokens', 0)
                )
            
            return ChatResponse(
                id=data.get('id', str(uuid.uuid4())),
                object=data.get('object', 'chat.completion'),
                created=data.get('created', int(time.time())),
                model=data.get('model', self.config.model),
                choices=choices,
                usage=usage
            )
        
        except Exception as e:
            logger.error(f"Failed to parse response: {e}")
            logger.error(f"Response data: {json.dumps(data, indent=2)}")
            raise AIClientError(f"Failed to parse response: {str(e)}")
    
    def _parse_text_tool_calls(self, content: str) -> Optional[List]:
        """从文本内容中解析工具调用"""
        import re
        from .models import ToolCall
        
        tool_calls = []
        
        # 格式1: <tool_code>函数调用</tool_code> 格式
        tool_code_pattern = r'<tool_code>\s*([^(]+)\(([^)]*)\)\s*</tool_code>'
        tool_matches = re.findall(tool_code_pattern, content)
        
        for tool_name, args_str in tool_matches:
            tool_name = tool_name.strip()
            
            # 解析参数
            parameters = {}
            if args_str.strip():
                # 简单解析字符串参数，支持引号包围的字符串
                args_str = args_str.strip()
                if args_str.startswith('"') and args_str.endswith('"'):
                    # 单个字符串参数
                    location = args_str.strip('"')
                    if tool_name == 'get_weather':
                        parameters['location'] = location
                    elif tool_name == 'web_search':
                        parameters['query'] = location
                    elif tool_name == 'calculator':
                        parameters['expression'] = location
                else:
                    # 尝试解析其他格式
                    parameters['query'] = args_str
            
            # 映射工具名称到实际的MCP工具名称
            tool_name_mapping = {
                'get_weather': 'weather_query',
                'web_search': 'web_search',
                'calculator': 'calculator'
            }
            
            actual_tool_name = tool_name_mapping.get(tool_name, tool_name)
            
            # 创建工具调用对象
            tool_call = ToolCall(
                id=f"call_{uuid.uuid4().hex[:8]}",
                type="function",
                function={
                    "name": actual_tool_name,
                    "arguments": json.dumps(parameters, ensure_ascii=False)
                }
            )
            tool_calls.append(tool_call)
            
            logger.info(f"解析到工具调用: {actual_tool_name} with parameters: {parameters}")
        
        # 格式2: <tool=工具名><parameter=参数名>参数值</parameter></tool> 格式
        tool_xml_pattern = r'<tool=([^>]+)>([^<]*(?:<parameter=[^>]+>[^<]*</parameter>[^<]*)*)</tool>'
        param_pattern = r'<parameter=([^>]+)>([^<]*)</parameter>'
        
        xml_tool_matches = re.findall(tool_xml_pattern, content)
        
        for tool_name, params_text in xml_tool_matches:
            tool_name = tool_name.strip()
            
            # 解析参数
            parameters = {}
            param_matches = re.findall(param_pattern, params_text)
            
            for param_name, param_value in param_matches:
                parameters[param_name] = param_value.strip()
            
            # 映射工具名称到实际的MCP工具名称
            tool_name_mapping = {
                'weather': 'weather_query',
                'web_search': 'web_search',
                'calculator': 'calculator'
            }
            
            actual_tool_name = tool_name_mapping.get(tool_name, tool_name)
            
            # 创建工具调用对象
            tool_call = ToolCall(
                id=f"call_{uuid.uuid4().hex[:8]}",
                type="function",
                function={
                    "name": actual_tool_name,
                    "arguments": json.dumps(parameters, ensure_ascii=False)
                }
            )
            tool_calls.append(tool_call)
            
            logger.info(f"解析到工具调用: {actual_tool_name} with parameters: {parameters}")
        
        # 格式3: <tool=工具名><参数名=参数值></tool> 简化格式
        simple_xml_pattern = r'<tool=([^>]+)>([^<]*)</tool>'
        simple_xml_matches = re.findall(simple_xml_pattern, content)
        
        for tool_name, params_text in simple_xml_matches:
            tool_name = tool_name.strip()
            params_text = params_text.strip()
            
            # 解析简化的参数格式 <city=武汉>
            parameters = {}
            simple_param_pattern = r'<([^=]+)=([^>]+)>'
            simple_param_matches = re.findall(simple_param_pattern, params_text)
            
            for param_name, param_value in simple_param_matches:
                parameters[param_name.strip()] = param_value.strip()
            
            # 如果没有找到参数，尝试直接解析文本内容
            if not parameters and params_text:
                # 对于天气工具，默认参数是location
                if tool_name == 'weather':
                    parameters['location'] = params_text
                elif tool_name == 'web_search':
                    parameters['query'] = params_text
                elif tool_name == 'calculator':
                    parameters['expression'] = params_text
            
            # 映射工具名称到实际的MCP工具名称
            tool_name_mapping = {
                'weather': 'weather_query',
                'web_search': 'web_search',
                'calculator': 'calculator'
            }
            
            actual_tool_name = tool_name_mapping.get(tool_name, tool_name)
            
            # 创建工具调用对象
            tool_call = ToolCall(
                id=f"call_{uuid.uuid4().hex[:8]}",
                type="function",
                function={
                    "name": actual_tool_name,
                    "arguments": json.dumps(parameters, ensure_ascii=False)
                }
            )
            tool_calls.append(tool_call)
            
            logger.info(f"解析到工具调用: {actual_tool_name} with parameters: {parameters}")
        
        # 格式4: <tool>工具名</tool> 最简格式
        basic_tool_pattern = r'<tool>\s*([^<]+)\s*</tool>'
        basic_tool_matches = re.findall(basic_tool_pattern, content)
        
        for tool_name in basic_tool_matches:
            tool_name = tool_name.strip()
            
            # 对于基本格式，需要从上下文推断参数
            parameters = {}
            
            # 从用户输入中提取位置信息（简单的关键词匹配）
            if tool_name == 'weather':
                # 尝试从内容中提取城市名
                city_patterns = [
                    r'([\u4e00-\u9fa5]+)(?:的?天气|什么天气)',
                    r'天气.*?([\u4e00-\u9fa5]+)',
                    r'([\u4e00-\u9fa5]+).*?天气'
                ]
                
                city = None
                for pattern in city_patterns:
                    match = re.search(pattern, content)
                    if match:
                        city = match.group(1)
                        break
                
                if city:
                    parameters['location'] = city
                else:
                    parameters['location'] = '北京'  # 默认城市
            
            # 映射工具名称到实际的MCP工具名称
            tool_name_mapping = {
                'weather': 'weather_query',
                'web_search': 'web_search',
                'calculator': 'calculator'
            }
            
            actual_tool_name = tool_name_mapping.get(tool_name, tool_name)
            
            # 创建工具调用对象
            tool_call = ToolCall(
                id=f"call_{uuid.uuid4().hex[:8]}",
                type="function",
                function={
                    "name": actual_tool_name,
                    "arguments": json.dumps(parameters, ensure_ascii=False)
                }
            )
            tool_calls.append(tool_call)
            
            logger.info(f"解析到工具调用: {actual_tool_name} with parameters: {parameters}")
        
        return tool_calls if tool_calls else None
    
    def _parse_stream_response(self, data: Dict[str, Any]) -> StreamResponse:
        """解析流式响应数据"""
        try:
            # 解析choices
            choices = []
            for choice_data in data.get('choices', []):
                choice = StreamChoice(
                    index=choice_data.get('index', 0),
                    delta=choice_data.get('delta', {}),
                    finish_reason=choice_data.get('finish_reason')
                )
                choices.append(choice)
            
            return StreamResponse(
                id=data.get('id', str(uuid.uuid4())),
                object=data.get('object', 'chat.completion.chunk'),
                created=data.get('created', int(time.time())),
                model=data.get('model', self.config.model),
                choices=choices
            )
        
        except Exception as e:
            logger.error(f"Failed to parse stream response: {e}")
            logger.error(f"Stream data: {json.dumps(data, indent=2)}")
            raise AIClientError(f"Failed to parse stream response: {str(e)}")
    
    async def test_connection(self) -> bool:
        """测试连接"""
        try:
            test_messages = [
                ChatMessage.system("You are a helpful assistant."),
                ChatMessage.user("Hello")
            ]
            
            response = await self.chat_completion(
                messages=test_messages,
                max_tokens=10
            )
            
            return response is not None and len(response.choices) > 0
        
        except Exception as e:
            logger.error(f"Connection test failed: {e}")
            return False
    
    def __del__(self):
        """析构函数"""
        if hasattr(self, '_session') and self._session and not self._session.closed:
            # 在事件循环中关闭会话
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    loop.create_task(self.close())
                else:
                    loop.run_until_complete(self.close())
            except Exception:
                pass  # 忽略清理时的错误