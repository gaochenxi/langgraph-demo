"""
简化的混合参数传递客户端
演示如何在同一个调用中使用Input和Config传递不同参数
"""

import asyncio
import uuid
from langchain_core.messages import HumanMessage
from langgraph_sdk import get_client

class SimpleHybridClient:
    """简化的混合参数传递客户端"""
    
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
    
    async def simple_chat(self, message: str, 
                         user_name: str = None,
                         user_language: str = "zh",
                         thread_id: str = None):
        """
        简化的混合参数聊天
        
        Args:
            message: 用户消息
            user_name: 用户姓名（通过State传递）
            user_language: 用户语言（通过Config传递）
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
                "messages": [HumanMessage(content=message)]
            }
            
            # 只添加非None的State参数
            if user_name is not None:
                input_message["user_name"] = user_name
            
            # 构建Config（配置参数）
            config = {
                "configurable": {
                    "user_language": user_language
                }
            }
            
            print(f"📤 Input参数: user_name='{user_name}'")
            print(f"⚙️  Config参数: user_language='{user_language}'")
            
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
                    for message in reversed(messages):
                        if message.get('type') == 'ai' or message.get('role') == 'assistant':
                            return message.get('content', str(message))
                    return messages[-1].get('content', str(messages[-1]))
            
            return "未收到回复"
            
        except Exception as e:
            print(f"❌ 调用失败: {e}")
            return None

async def interactive_simple_demo():
    """交互式简化演示"""
    print("🎯 交互式简化混合参数演示")
    print("=" * 40)
    
    client = SimpleHybridClient()
    
    # 收集参数
    user_name = input("👤 用户姓名 (可选): ").strip() or None
    user_language = input("🌐 语言偏好 (zh/en/fr) [zh]: ").strip() or "zh"
    
    print(f"\n✅ 参数设置:")
    print(f"   Input(State): user_name='{user_name}'")
    print(f"   Config: user_language='{user_language}'")
    
    thread_id = str(uuid.uuid4())
    print(f"🆔 会话线程: {thread_id}")
    
    print("\n开始对话（输入 'quit' 退出）:")
    
    while True:
        user_input = input(f"\n{user_name or '用户'}: ").strip()
        
        if user_input.lower() in ['quit', 'exit', 'q']:
            print("👋 再见！")
            break
        
        if not user_input:
            continue
        
        print("🔄 正在处理...")
        
        response = await client.simple_chat(
            message=user_input,
            user_name=user_name,
            user_language=user_language,
            thread_id=thread_id
        )
        
        if response:
            print(f"🤖 AI: {response}")
        else:
            print("❌ 无法获取回复")

def main():
    """主函数"""
    asyncio.run(interactive_simple_demo())

if __name__ == "__main__":
    main()