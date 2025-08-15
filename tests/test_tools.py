#!/usr/bin/env python3
"""测试工具命令的脚本"""

import asyncio
import sys
import os

# 添加项目根目录到Python路径
# 使用os.path.abspath获取当前文件的绝对路径，然后直接获取项目根目录
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, project_root)

# 添加src目录到Python路径
src_path = os.path.join(project_root, 'src')
sys.path.insert(0, src_path)

from main import AIQAApplication

async def test_tools_command():
    """测试工具命令"""
    app = AIQAApplication()
    
    try:
        # 初始化应用
        await app.initialize()
        print("应用初始化成功")
        
        # 测试获取可用工具
        tools = app.get_available_tools()
        print(f"\n可用工具数量: {len(tools)}")
        
        print("\n可用工具:")
        for tool in tools:
            print(f"- {tool['name']}: {tool['description']}")
        
        # 测试系统状态
        status = app.get_service_status()
        print("\n系统状态:")
        for key, value in status.items():
            print(f"- {key}: {value}")
            
    except Exception as e:
        print(f"测试失败: {e}")
        import traceback
        traceback.print_exc()
    
    finally:
        await app.close()
        print("\n测试完成")

if __name__ == "__main__":
    asyncio.run(test_tools_command())