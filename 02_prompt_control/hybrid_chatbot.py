"""
简化的混合参数传递聊天机器人
演示Input（State）和Config两种参数传递方式
"""

import getpass
import os
from typing import TypedDict, Annotated, Optional
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig

def _set_env(var: str):
    if not os.environ.get(var):
        os.environ[var] = getpass.getpass(f"{var}: ")

_set_env("OPENROUTER_API_KEY")

# 简化的状态类型
class HybridState(TypedDict):
    messages: Annotated[list, add_messages]
    user_name: Optional[str]  # 通过State传递
    # user_language 通过Config传递

# 简化的Prompt模板
SIMPLE_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """你是一名友好的助手。

用户信息：
- 姓名：{user_name}
- 语言偏好：{user_language}

请根据用户的语言偏好回复：
- 如果user_language是'zh'，请用中文回复
- 如果user_language是'en'，请用英文回复
- 如果user_language是'fr'，请用法语回复

请称呼用户的姓名，保持友好和专业。"""),
    MessagesPlaceholder(variable_name="messages"),
])

def create_hybrid_chatbot():
    """创建简化的混合参数传递聊天机器人"""
    
    # 初始化语言模型
    llm = ChatOpenAI(
        api_key=os.getenv("OPENROUTER_API_KEY"),
        base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        model="openai/gpt-4o-mini",
        default_headers={
            "HTTP-Referer": os.getenv("OPENROUTER_SITE_URL"),
            "X-Title": os.getenv("OPENROUTER_SITE_NAME"),
        }
    )
    
    def simple_hybrid_node(state: HybridState, config: RunnableConfig):
        """
        简化的混合模式节点
        
        参数来源：
        - user_name: 从State获取（业务数据）
        - user_language: 从Config获取（用户配置）
        """
        
        # 从State获取参数
        user_name = state.get("user_name", "用户")
        
        # 从Config获取参数
        configurable = config.get("configurable", {})
        user_language = configurable.get("user_language", "zh")
        
        # 调试信息
        print(f"🔍 参数获取:")
        print(f"   📦 从State: user_name='{user_name}'")
        print(f"   ⚙️  从Config: user_language='{user_language}'")
        
        # 使用Prompt模板格式化消息
        formatted_prompt = SIMPLE_PROMPT.format_messages(
            user_name=user_name,
            user_language=user_language,
            messages=state["messages"]
        )
        
        print(formatted_prompt)

        # 调用LLM
        response = llm.invoke(formatted_prompt)
        
        return {"messages": [response]}
    
    # 创建状态图
    graph_builder = StateGraph(HybridState)
    
    # 添加节点
    graph_builder.add_node("simple_hybrid", simple_hybrid_node)
    
    # 定义流程边
    graph_builder.add_edge(START, "simple_hybrid")
    graph_builder.add_edge("simple_hybrid", END)
    
    # 编译图并返回
    return graph_builder.compile()

def demo_simple_hybrid():
    """演示简化的混合参数传递"""
    print("🎯 简化混合参数传递演示")
    print("=" * 50)
    
    chatbot = create_hybrid_chatbot()
    
    # 场景1：中文用户
    print("\n📋 场景1: 中文用户")
    print("   - user_name 通过State传递")
    print("   - user_language 通过Config传递")
    
    state = {
        "messages": [HumanMessage(content="你好，我需要帮助")],
        "user_name": "张三"  # State参数
    }
    
    config = {
        "configurable": {
            "user_language": "zh"  # Config参数
        }
    }
    
    result = chatbot.invoke(state, config)
    print(f"🤖 AI回复: {result['messages'][-1].content}")
    print("-" * 50)
    
    # 场景2：英文用户（只改Config）
    print("\n📋 场景2: 英文用户（只修改语言配置）")
    
    state_en = {
        "messages": [HumanMessage(content="Hello, I need help")],
        "user_name": "John"  # State参数相同
    }
    
    config_en = {
        "configurable": {
            "user_language": "en"  # 只修改语言
        }
    }
    
    result = chatbot.invoke(state_en, config_en)
    print(f"🤖 AI回复: {result['messages'][-1].content}")
    print("-" * 50)
    
    # 场景3：使用默认值
    print("\n📋 场景3: 使用默认值")
    
    minimal_state = {
        "messages": [HumanMessage(content="Hi there")]
        # user_name 缺失，将使用默认值 "用户"
    }
    
    minimal_config = {
        "configurable": {}
        # user_language 缺失，将使用默认值 "zh"
    }
    
    result = chatbot.invoke(minimal_state, minimal_config)
    print(f"🤖 AI回复: {result['messages'][-1].content}")

if __name__ == "__main__":
    demo_simple_hybrid()

# 创建可直接导入使用的图实例
app = create_hybrid_chatbot()