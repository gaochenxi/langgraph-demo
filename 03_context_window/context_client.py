"""
Context管理的客户端
支持多对话和跨对话Store测试
"""

import asyncio
import uuid
from langchain_core.messages import HumanMessage
from langgraph_sdk import get_client

class ContextClient:
    """Context管理的聊天客户端"""
    
    def __init__(self, server_url: str = "http://127.0.0.1:2025"):
        self.client = get_client(url=server_url)
        self.assistant_id = None
    
    async def initialize(self):
        """初始化，获取assistant_id"""
        if self.assistant_id is None:
            assistants = await self.client.assistants.search()
            if assistants and len(assistants) > 0:
                target_assistant = None
                for assistant in assistants:
                    if assistant.get('graph_id') == 'agent':
                        target_assistant = assistant
                        break
                
                if target_assistant is None and assistants:
                    target_assistant = assistants[0]
                
                if target_assistant:
                    self.assistant_id = target_assistant['assistant_id']
                    print(f"🔗 连接到助手: {target_assistant['name']} (ID: {self.assistant_id})")
                else:
                    raise Exception("未找到可用的助手")
            else:
                raise Exception("服务器上没有部署的助手")
    
    async def context_chat(self, message: str,
                          user_name: str = "用户",
                          user_language: str = "zh",
                          context_window_size: int = 10,
                          enable_tool_filtering: bool = True,
                          enable_compression: bool = True,
                          enable_window_trim: bool = True,
                          enable_message_deletion: bool = False,
                          thread_id: str = None):
        """
        Context感知的聊天
        
        Args:
            message: 用户消息
            user_name: 用户名（State）
            user_language: 语言偏好（Config）
            context_window_size: Context窗口大小
            enable_tool_filtering: 启用工具过滤
            enable_compression: 启用压缩
            enable_window_trim: 启用基于条数的窗口修剪
            thread_id: 会话线程ID
        """
        try:
            if self.assistant_id is None:
                await self.initialize()
            
            if thread_id is None:
                thread_id = str(uuid.uuid4())
            
            # 确保thread存在
            try:
                await self.client.threads.get(thread_id)
            except:
                await self.client.threads.create(thread_id=thread_id)
                print(f"📝 创建新对话线程: {thread_id}")
            
            # 构建Input消息（State参数）
            input_message = {
                "messages": [HumanMessage(content=message)],
                "user_name": user_name,
                "context_window_size": context_window_size,
                "enable_tool_filtering": enable_tool_filtering,
                "enable_compression": enable_compression,
                "enable_window_trim": enable_window_trim,
                "enable_message_deletion": enable_message_deletion
            }
            
            # 构建Config（配置参数）
            config = {
                "configurable": {
                    "user_language": user_language
                }
            }
            
            print(f"📤 Context设置: 窗口={context_window_size}, 工具过滤={enable_tool_filtering}, 压缩={enable_compression}, 窗口修剪={enable_window_trim}, 消息删除={enable_message_deletion}")
            print(f"⚙️  语言设置: {user_language}")
            
            # 发送请求
            response = await self.client.runs.create(
                assistant_id=self.assistant_id,
                thread_id=thread_id,
                input=input_message,
                config=config
            )
            
            run_id = response.get('run_id') if isinstance(response, dict) else response.run_id
            result = await self.client.runs.join(thread_id=thread_id, run_id=run_id)
            
            # 提取AI回复
            if result and 'messages' in result:
                messages = result['messages']
                if messages:
                    # 返回最后一条AI消息
                    for message in reversed(messages):
                        if message.get('type') == 'ai' or message.get('role') == 'assistant':
                            return message.get('content', str(message))
                    return messages[-1].get('content', str(messages[-1]))
            
            return "未收到回复"
            
        except Exception as e:
            print(f"❌ 调用失败: {e}")
            return None

async def demo_context_scenarios():
    """演示Context管理的各种场景"""
    print("🎯 Context管理场景演示")
    print("=" * 70)
    
    client = ContextClient()
    
    # 场景1：窗口大小控制
    print("\n📋 场景1: 窗口大小控制")
    print("模拟长对话，测试FIFO窗口控制")
    print("-" * 50)
    
    thread1 = str(uuid.uuid4())
    test_messages = [
        #"你好，我是张三",
        #"今天天气怎么样？",
        #"请帮我计算 10 + 5",
        "我喜欢篮球和游泳",
        #"你能推荐一些运动吗？",
        #"刚才的计算结果是多少？"
    ]
    
    for i, msg in enumerate(test_messages):
        print(f"\n轮次 {i+1}: {msg}")
        response = await client.context_chat(
            message=msg,
            user_name="张三",
            context_window_size=100,  # 小窗口测试
            enable_tool_filtering=False,
            enable_compression=False,
            enable_window_trim=False,
            enable_message_deletion=False,  # 测试消息删除
            thread_id=thread1
        )
        if response:
            print(f"回复: {response[:100]}...")
    
def main():
    """主函数"""
    asyncio.run(demo_context_scenarios())

if __name__ == "__main__":
    main()