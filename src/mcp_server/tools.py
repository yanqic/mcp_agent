"""示例MCP工具实现"""

import aiohttp
import asyncio
import json
import re
import urllib.parse
from typing import Any, Dict, List
import logging
from bs4 import BeautifulSoup

from .base import BaseMCPTool, ToolParameter, ToolResult
from ..config.settings import settings

logger = logging.getLogger(__name__)


class WeatherTool(BaseMCPTool):
    """天气查询工具"""
    
    def __init__(self):
        super().__init__(
            name="weather_query",
            description="查询指定城市的天气信息"
        )
        # 从配置中读取天气API设置
        weather_config = settings.weather_config
        self.api_key = weather_config.api_key
        self.base_url = f"{weather_config.api_url}/weather"
        self.default_units = weather_config.default_units
        self.default_lang = weather_config.default_lang
    
    def _setup_parameters(self) -> None:
        """设置工具参数"""
        self.add_parameter(ToolParameter(
            name="city",
            type="string",
            description="要查询天气的城市名称",
            required=True
        ))
        self.add_parameter(ToolParameter(
            name="country",
            type="string",
            description="国家代码（可选，如CN、US等）",
            required=False
        ))
        self.add_parameter(ToolParameter(
            name="units",
            type="string",
            description="温度单位",
            required=False,
            default="metric",
            enum=["metric", "imperial", "kelvin"]
        ))
        self.add_parameter(ToolParameter(
            name="lang",
            type="string",
            description="语言代码",
            required=False,
            default="zh_cn"
        ))
    
    async def execute(self, **kwargs) -> ToolResult:
        """执行天气查询"""
        city = kwargs.get("city")
        country = kwargs.get("country")
        units = kwargs.get("units", self.default_units)
        lang = kwargs.get("lang", self.default_lang)
        
        logger.info(f"开始执行天气查询 - 城市: {city}, 国家: {country}, 单位: {units}, 语言: {lang}")
        
        # 中文城市名称映射到英文
        city_mapping = {
            "武汉": "Wuhan",
            "北京": "Beijing", 
            "上海": "Shanghai",
            "广州": "Guangzhou",
            "深圳": "Shenzhen",
            "杭州": "Hangzhou",
            "南京": "Nanjing",
            "成都": "Chengdu",
            "重庆": "Chongqing",
            "西安": "Xian",
            "天津": "Tianjin",
            "苏州": "Suzhou",
            "青岛": "Qingdao",
            "大连": "Dalian",
            "厦门": "Xiamen"
        }
        
        # 如果是中文城市名，转换为英文
        if city in city_mapping:
            city = city_mapping[city]
        
        # 构建查询字符串，默认添加中国国家代码
        if country:
            query = f"{city},{country}"
        else:
            # 对于中文城市，默认添加CN国家代码
            original_city = kwargs.get("city")
            if original_city in city_mapping:
                query = f"{city},CN"
            else:
                query = city
        
        # 如果没有配置API密钥，返回模拟数据
        if not self.api_key:
            logger.warning(f"天气API密钥未配置，返回模拟数据 - 查询城市: {kwargs.get('city')}")
            return ToolResult(
                success=True,
                data={
                    "city": city,
                    "country": country or "未知",
                    "temperature": "22°C",
                    "description": "晴天",
                    "humidity": "65%",
                    "wind_speed": "5 km/h",
                    "note": "这是模拟数据，请配置真实的天气API密钥"
                },
                metadata={"source": "mock"}
            )
        
        try:
            params = {
                "q": query,
                "appid": self.api_key,
                "units": units,
                "lang": lang
            }
            
            logger.info(f"正在调用天气API - URL: {self.base_url}, 参数: {params}")
            async with aiohttp.ClientSession() as session:
                async with session.get(self.base_url, params=params) as response:
                    if response.status == 200:
                        data = await response.json()
                        
                        # 解析天气数据
                        weather_info = {
                            "city": data.get("name", city),
                            "country": data.get("sys", {}).get("country", ""),
                            "temperature": f"{data.get('main', {}).get('temp', 0):.1f}°C",
                            "feels_like": f"{data.get('main', {}).get('feels_like', 0):.1f}°C",
                            "description": data.get("weather", [{}])[0].get("description", ""),
                            "humidity": f"{data.get('main', {}).get('humidity', 0)}%",
                            "pressure": f"{data.get('main', {}).get('pressure', 0)} hPa",
                            "wind_speed": f"{data.get('wind', {}).get('speed', 0)} m/s",
                            "visibility": f"{data.get('visibility', 0) / 1000:.1f} km"
                        }
                        
                        logger.info(f"天气API调用成功 - 城市: {weather_info['city']}, 温度: {weather_info['temperature']}, 天气: {weather_info['description']}")
                        
                        return ToolResult(
                            success=True,
                            data=weather_info,
                            metadata={"source": "openweathermap"}
                        )
                    else:
                        error_data = await response.json()
                        error_msg = error_data.get('message', 'Unknown error')
                        logger.error(f"天气API调用失败 - 状态码: {response.status}, 错误: {error_msg}")
                        return ToolResult(
                            success=False,
                            error=f"Weather API error: {error_msg}"
                        )
        
        except Exception as e:
            logger.error(f"天气API调用异常 - 错误: {str(e)}")
            return ToolResult(
                success=False,
                error=f"Failed to fetch weather data: {str(e)}"
            )


class WebSearchTool(BaseMCPTool):
    """网页搜索工具"""
    
    def __init__(self):
        super().__init__(
            name="web_search",
            description="在互联网上搜索信息"
        )
        self.api_key = None  # 需要配置搜索API密钥
        self.search_engine = "duckduckgo"  # 默认使用DuckDuckGo
    
    def _setup_parameters(self) -> None:
        """设置工具参数"""
        self.add_parameter(ToolParameter(
            name="query",
            type="string",
            description="搜索查询词",
            required=True
        ))
        self.add_parameter(ToolParameter(
            name="num_results",
            type="integer",
            description="返回结果数量",
            required=False,
            default=5
        ))
        self.add_parameter(ToolParameter(
            name="language",
            type="string",
            description="搜索语言",
            required=False,
            default="zh-cn"
        ))
        self.add_parameter(ToolParameter(
            name="safe_search",
            type="boolean",
            description="是否启用安全搜索",
            required=False,
            default=True
        ))
    
    async def execute(self, **kwargs) -> ToolResult:
        """执行网页搜索"""
        query = kwargs.get("query")
        num_results = kwargs.get("num_results", 5)
        language = kwargs.get("language", "zh-cn")
        safe_search = kwargs.get("safe_search", True)
        
        logger.info(f"开始执行网页搜索 - 查询: {query}, 结果数量: {num_results}, 语言: {language}, 安全搜索: {safe_search}")
        
        try:
            # 尝试使用真实的DuckDuckGo搜索
            results = await self._search_duckduckgo(query, num_results, language, safe_search)
            
            if results:
                logger.info(f"网页搜索成功 - 查询: {query}, 返回结果数量: {len(results)}")
                return ToolResult(
                    success=True,
                    data={
                        "query": query,
                        "total_results": len(results),
                        "results": results,
                        "source": "duckduckgo"
                    },
                    metadata={
                        "source": "duckduckgo",
                        "language": language,
                        "safe_search": safe_search
                    }
                )
            else:
                # 如果搜索失败，返回模拟结果
                logger.warning(f"DuckDuckGo搜索失败，返回模拟数据 - 查询: {query}")
                return await self._get_mock_results(query, num_results, language, safe_search)
                
        except Exception as e:
            logger.error(f"网页搜索异常 - 查询: {query}, 错误: {str(e)}")
            # 发生异常时返回模拟结果
            return await self._get_mock_results(query, num_results, language, safe_search)
    
    async def _search_duckduckgo(self, query: str, num_results: int, language: str = "zh-cn", safe_search: bool = True) -> List[Dict[str, str]]:
        """使用DuckDuckGo搜索"""
        try:
            # 构建搜索URL
            encoded_query = urllib.parse.quote_plus(query)
            safe_param = "1" if safe_search else "-1"
            url = f"https://html.duckduckgo.com/html/?q={encoded_query}&kl={language}&safe={safe_param}"
            
            logger.info(f"DuckDuckGo搜索URL: {url}")
            
            # 设置请求头
            headers = {
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'zh-CN,zh;q=0.9,en;q=0.8',
                'Accept-Encoding': 'gzip, deflate',
                'Connection': 'keep-alive',
                'Upgrade-Insecure-Requests': '1'
            }
            
            # 发送请求
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=10)) as session:
                async with session.get(url, headers=headers) as response:
                    if response.status == 200:
                        html_content = await response.text()
                        return self._parse_duckduckgo_results(html_content, num_results)
                    else:
                        logger.error(f"DuckDuckGo搜索请求失败，状态码: {response.status}")
                        return []
                        
        except asyncio.TimeoutError:
            logger.error(f"DuckDuckGo搜索超时 - 查询: {query}")
            return []
        except Exception as e:
            logger.error(f"DuckDuckGo搜索异常 - 查询: {query}, 错误: {str(e)}")
            return []
    
    def _parse_duckduckgo_results(self, html_content: str, num_results: int) -> List[Dict[str, str]]:
        """解析DuckDuckGo搜索结果"""
        try:
            soup = BeautifulSoup(html_content, 'html.parser')
            results = []
            
            # 查找搜索结果
            result_divs = soup.find_all('div', class_='result')
            
            for div in result_divs[:num_results]:
                try:
                    # 提取标题和链接
                    title_link = div.find('a', class_='result__a')
                    if not title_link:
                        continue
                        
                    title = title_link.get_text(strip=True)
                    url = title_link.get('href', '')
                    
                    # 提取摘要
                    snippet_div = div.find('div', class_='result__snippet')
                    snippet = snippet_div.get_text(strip=True) if snippet_div else ""
                    
                    # 清理URL（DuckDuckGo可能会包装链接）
                    if url.startswith('/l/?uddg='):
                        # 解码DuckDuckGo的重定向URL
                        url = urllib.parse.unquote(url.split('uddg=')[1])
                    
                    if title and url:
                        results.append({
                            "title": title,
                            "url": url,
                            "snippet": snippet,
                            "source": "DuckDuckGo"
                        })
                        
                except Exception as e:
                    logger.warning(f"解析单个搜索结果失败: {str(e)}")
                    continue
            
            logger.info(f"成功解析DuckDuckGo搜索结果: {len(results)}个")
            return results
            
        except Exception as e:
            logger.error(f"解析DuckDuckGo搜索结果失败: {str(e)}")
            return []
    
    async def _get_mock_results(self, query: str, num_results: int, language: str, safe_search: bool) -> ToolResult:
        """获取模拟搜索结果"""
        mock_results = [
            {
                "title": f"关于'{query}'的搜索结果 1",
                "url": "https://example1.com",
                "snippet": f"这是关于{query}的详细信息。包含了相关的背景知识和最新动态。",
                "source": "示例网站1"
            },
            {
                "title": f"'{query}'相关资讯",
                "url": "https://example2.com",
                "snippet": f"最新的{query}资讯和分析报告，提供深入的见解和专业观点。",
                "source": "示例网站2"
            },
            {
                "title": f"{query}完整指南",
                "url": "https://example3.com",
                "snippet": f"全面的{query}指南，包括基础知识、高级技巧和实用建议。",
                "source": "示例网站3"
            }
        ]
        
        # 限制结果数量
        results = mock_results[:min(num_results, len(mock_results))]
        
        logger.info(f"返回模拟搜索结果 - 查询: {query}, 返回结果数量: {len(results)}")
        
        return ToolResult(
            success=True,
            data={
                "query": query,
                "total_results": len(results),
                "results": results,
                "note": "这是模拟搜索结果，真实搜索暂时不可用"
            },
            metadata={
                "source": "mock",
                "language": language,
                "safe_search": safe_search
            }
        )


class CalculatorTool(BaseMCPTool):
    """计算器工具"""
    
    def __init__(self):
        super().__init__(
            name="calculator",
            description="执行数学计算"
        )
    
    def _setup_parameters(self) -> None:
        """设置工具参数"""
        self.add_parameter(ToolParameter(
            name="expression",
            type="string",
            description="要计算的数学表达式",
            required=True
        ))
    
    async def execute(self, **kwargs) -> ToolResult:
        """执行计算"""
        expression = kwargs.get("expression", "")
        
        logger.info(f"开始执行计算 - 表达式: {expression}")
        
        try:
            # 安全的数学表达式计算
            # 只允许基本的数学运算
            allowed_chars = set("0123456789+-*/().= ")
            if not all(c in allowed_chars for c in expression):
                logger.warning(f"计算表达式包含不允许的字符 - 表达式: {expression}")
                return ToolResult(
                    success=False,
                    error="表达式包含不允许的字符"
                )
            
            # 移除等号后的部分（如果有）
            if "=" in expression:
                expression = expression.split("=")[0].strip()
            
            # 计算结果
            result = eval(expression)
            
            logger.info(f"计算成功 - 表达式: {expression}, 结果: {result}")
            
            return ToolResult(
                success=True,
                data={
                    "expression": expression,
                    "result": result,
                    "formatted_result": f"{expression} = {result}"
                },
                metadata={"type": "calculation"}
            )
        
        except ZeroDivisionError:
            logger.error(f"计算除零错误 - 表达式: {expression}")
            return ToolResult(
                success=False,
                error="除零错误"
            )
        except SyntaxError:
            logger.error(f"计算语法错误 - 表达式: {expression}")
            return ToolResult(
                success=False,
                error="表达式语法错误"
            )
        except Exception as e:
            logger.error(f"计算异常 - 表达式: {expression}, 错误: {str(e)}")
            return ToolResult(
                success=False,
                error=f"计算错误: {str(e)}"
            )