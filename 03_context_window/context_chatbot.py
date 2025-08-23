"""
Context窗口管理的聊天机器人
演示原则3：掌控你的上下文窗口
"""

import getpass
import os
from typing import TypedDict, Annotated, Optional, List
from langgraph.graph import StateGraph, START, END, MessagesState
from langgraph.graph.message import add_messages
from langchain_core.messages import AnyMessage
from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore
from langchain_core.messages import RemoveMessage
from langgraph.config import get_store
from langchain_openai import ChatOpenAI
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_core.messages import HumanMessage, AIMessage, ToolMessage
from langchain_core.tools import tool
from langchain_core.runnables import RunnableConfig
from langchain_core.messages.utils import count_tokens_approximately
from langmem.short_term import SummarizationNode, RunningSummary
from langgraph.prebuilt import ToolNode
from context_utils import ContextManager, UserPreferenceStore, construct_context_enhanced_messages, print_messages


def _set_env(var: str):
    if not os.environ.get(var):
        os.environ[var] = getpass.getpass(f"{var}: ")

_set_env("OPENROUTER_API_KEY")

# Context感知的状态类型
class ContextAwareState(MessagesState):
    user_name: Optional[str]
    # Context管理内部变量
    context_window_size: Optional[int]
    enable_tool_filtering: Optional[bool]
    enable_compression: Optional[bool]
    enable_window_trim: Optional[bool]  # 控制是否启用基于条数的窗口修剪
    enable_message_deletion: Optional[bool]  # 控制是否启用消息删除
    summarized_messages: list[AnyMessage]
    context: dict[str, RunningSummary]  # SummarizationNode使用的context字段
    # 预处理结果
    processed_messages: Optional[list[AnyMessage]]  # Context增强后的消息
    user_preferences: Optional[list[str]]  # 用户偏好

# 简单的计算器工具
@tool
def add_numbers(a: float, b: float) -> float:
    """
    Add two numbers together.
    
    Args:
        a: First number
        b: Second number
    
    Returns:
        The sum of a and b
    """
    result = a + b
    print(f"🧮 工具调用: add({a}, {b}) = {result}")
    return result

# 优化的Prompt模板（去除重复的context_info）
OPTIMIZED_PROMPT = ChatPromptTemplate.from_messages([
    ("system", """你是一名专业的助手，能够根据用户信息提供个性化服务。

用户信息：
- 姓名：{user_name}
- 语言偏好：{user_language}

工具使用说明：
- 当用户需要数学计算时，使用add_numbers工具
- 如果用户提到运动偏好，请记住这些信息

请根据用户的语言偏好回复：
- 如果user_language是'zh'，请用中文回复
- 如果user_language是'en'，请用英文回复

请称呼用户姓名，提供个性化服务。上下文信息已包含在对话历史中。"""),
    MessagesPlaceholder(variable_name="messages"),
])

def create_context_chatbot():
    """创建Context管理的聊天机器人"""
    
    # 初始化组件
    llm = ChatOpenAI(
        api_key=os.getenv("OPENROUTER_API_KEY"),
        base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        model="openai/gpt-4o-mini",
        default_headers={
            "HTTP-Referer": os.getenv("OPENROUTER_SITE_URL"),
            "X-Title": os.getenv("OPENROUTER_SITE_NAME"),
        }
    )
    
    # 创建摘要模型（限制token输出）
    summarization_model = llm.bind(max_tokens=128)
    
    # 创建官方SummarizationNode
    summarization_node = SummarizationNode(
        token_counter=count_tokens_approximately,
        model=summarization_model,
        max_tokens=512,  # 消息总token数限制
        max_tokens_before_summary=50,  # 开始摘要的阈值
        max_summary_tokens=128,  # 摘要长度限制
        input_messages_key="processed_messages"
    )

    # 绑定工具到LLM
    tools = [add_numbers]
    llm_with_tools = llm.bind_tools(tools)
    
    def delete_messages_node(state: ContextAwareState):
        """消息删除节点，删除工具调用相关的消息 
        如果当前轮次正处于工具调用阶段，模型推理强依赖原始工具调用相关信息，则不删除工具调用相关消息
        """
        enable_deletion = state.get("enable_message_deletion", False)
        messages = state["messages"]
        
        if not enable_deletion:
            print(f"   ⏭️  消息删除已禁用，保持 {len(messages)} 条消息")
            return {"messages": []}  # 返回空列表，不删除任何消息
        
        # 找到所有工具调用相关的消息
        messages_to_remove = []
        
        print(f"   🔍  检查 {len(messages)} 条消息，寻找工具调用相关消息...")
        
        # 如果当前轮次正处于工具调用阶段，则不删除工具调用相关消息
        if len(messages) > 1 :
            last_message = messages[-1]
            if isinstance(last_message, ToolMessage) or \
                ((isinstance(last_message, AIMessage) and hasattr(last_message, 'tool_calls') and last_message.tool_calls)):
                print(f"   ⏭️  当前轮次正处于工具调用阶段，不删除工具调用相关消息")
                return {"messages": []}

        for i, msg in enumerate(messages):
            # 删除条件：
            # 1. AI消息且包含tool_calls
            # 2. ToolMessage（工具执行结果）
            if (isinstance(msg, AIMessage) and hasattr(msg, 'tool_calls') and msg.tool_calls):
                messages_to_remove.append(msg)
                #print(f"     - [{i+1}] AI消息(含tool_calls): {msg.id}")
            elif isinstance(msg, ToolMessage):
                messages_to_remove.append(msg)
                #print(f"     - [{i+1}] Tool消息: {msg.id}")
            else:
                msg_type = msg.__class__.__name__.replace("Message", "")
                #print(f"     ✓ [{i+1}] {msg_type}消息: 保留")
        
        if messages_to_remove:
            remove_ops = [RemoveMessage(id=m.id) for m in messages_to_remove]
            total_messages = len(messages)
            removed_count = len(remove_ops)
            remaining_count = total_messages - removed_count
            print(f"   🗑️  删除工具调用相关消息: {removed_count} 条，剩余 {remaining_count} 条 (总计 {total_messages} 条)")
            return {"messages": remove_ops}
        else:
            print(f"   ℹ️  没有找到工具调用相关的消息")
            return {"messages": []}
    
    async def preprocess_context_node(state: ContextAwareState, config: RunnableConfig):
        """Context预处理节点 - 负责消息过滤、窗口修剪、偏好处理和Context增强"""
        
        print(f"\n🔍 ===== Context预处理节点 =====")
        
        # 获取配置参数
        configurable = config.get("configurable", {})
        user_language = configurable.get("user_language", "zh")
        
        # 获取store（由LangGraph平台提供）
        store = get_store()
        user_store = UserPreferenceStore(store) if store else None
        
        # 获取状态变量
        user_name = state.get("user_name", "用户")
        window_size = state.get("context_window_size", 10)
        enable_tool_filtering = state.get("enable_tool_filtering", True)
        enable_compression = state.get("enable_compression", True)
        enable_window_trim = state.get("enable_window_trim", True)
        enable_message_deletion = state.get("enable_message_deletion", False)

        # 初始化Context管理器（窗口修剪+工具过滤）
        context_manager = ContextManager(
            window_size=window_size,
            enable_tool_filtering=enable_tool_filtering,
            enable_window_trim=enable_window_trim
        )
        
        print(f"   Context管理配置: 窗口={window_size}, 工具过滤={enable_tool_filtering}, 压缩={enable_compression}, 窗口修剪={enable_window_trim}, 消息删除={enable_message_deletion}")
        
        # 1.1 获取原始消息
        original_messages = state["messages"]
        processed_messages = original_messages.copy()
        
        print_messages(original_messages, "📥 原始输入消息")

        # 1.2 应用工具消息过滤
        if enable_tool_filtering and len(processed_messages) > 3:
            processed_messages = context_manager.filter_tool_messages(processed_messages)
            print(f"   工具过滤: {len(original_messages)} -> {len(processed_messages)} 条消息")
            print_messages(processed_messages, "🔧 工具过滤后")
        
        # 1.3 应用窗口修剪
        original_count = len(processed_messages)
        processed_messages = context_manager.window_trim(processed_messages)
        
        if len(processed_messages) < original_count:
            print_messages(processed_messages, "📏 窗口修剪后")
            print(f"   🔄 窗口修剪: {original_count} -> {len(processed_messages)} 条消息")
        
        # 1.4 用户偏好处理
        user_preferences = []
        if user_store:
            try:
                user_preferences = await user_store.load_sports_preference(user_name)
                # 检查并保存新的用户偏好
                latest_user_msg = None
                for msg in reversed(original_messages):
                    if isinstance(msg, HumanMessage):
                        latest_user_msg = msg.content
                        break
                
                if latest_user_msg:
                    new_sports = await user_store.extract_and_save_sports(user_name, latest_user_msg)
                    if new_sports:
                        user_preferences.extend(new_sports)
                        user_preferences = list(set(user_preferences))  # 去重
            except Exception as e:
                print(f"   ⚠️  Store操作失败: {e}")
                import traceback
                traceback.print_exc()
        else:
            print(f"   ℹ️  Store不可用，跳过偏好处理")
        
                
        print_messages(processed_messages, " Preprocessed后消息")
        # 返回预处理结果
        return {
            "processed_messages": processed_messages,
            "user_preferences": user_preferences
        }
    
    async def context_aware_node(state: ContextAwareState, config: RunnableConfig):
        """Context感知的对话节点 - 统一的模型调用和回复生成"""
        print(f"\n🤖 ===== 模型调用节点 =====")
        return await _generate_model_response(state, config)
    
    async def _generate_model_response(state: ContextAwareState, config: RunnableConfig):
        """统一的模型回复生成函数"""
        
        # 获取配置参数
        configurable = config.get("configurable", {})
        user_language = configurable.get("user_language", "zh")
        user_name = state.get("user_name", "用户")
        
        # summary 节点的默认输出
        summarized_messages = state.get("summarized_messages", [])
        print_messages(summarized_messages, "🔍 摘要消息")
        
        # 获取Context信息
        user_preferences = state.get("user_preferences", [])
        
        print(f"   📋 Context信息: 偏好={user_preferences}, 摘要存在={bool(summarized_messages)}")
        
        enhanced_messages = construct_context_enhanced_messages(
            summarized_messages, user_preferences
        )
        print_messages(enhanced_messages, "✨ Context增强后")
        
        # 生成模型回复
        formatted_prompt = OPTIMIZED_PROMPT.format_messages(
            user_name=user_name,
            user_language=user_language,
            messages=enhanced_messages
        )
        
        response = await llm_with_tools.ainvoke(formatted_prompt)
        print(f"   💬 模型回复: {response.content[:100]}...")
        if response.tool_calls:
            print(f"   🔧 检测到 {len(response.tool_calls)} 个工具调用，将路由到ToolNode")
        
        # 简化的返回结果（ToolNode会自动处理messages字段）
        return {"messages": [response]}
    
    # 条件路由函数
    def should_continue(state: ContextAwareState):
        """检查是否需要工具调用"""
        messages = state["messages"]
        last_message = messages[-1] if messages else None
        
        # 检查最新消息是否包含工具调用
        if (hasattr(last_message, 'tool_calls') and 
            last_message.tool_calls and 
            len(last_message.tool_calls) > 0):
            print(f"   🔀 路由决策: 发现工具调用，路由到tools节点")
            return "tools"
        else:
            print(f"   🔀 路由决策: 无工具调用，结束流程")
            return "end"
    
    # 创建ToolNode
    tool_node = ToolNode(tools)
    
    # 创建状态图
    graph_builder = StateGraph(ContextAwareState)
    
    # 添加节点：删除 -> 摘要 -> 预处理 -> 对话 ⇄ 工具
    graph_builder.add_node("delete_messages", delete_messages_node)
    graph_builder.add_node("summarize", summarization_node)
    graph_builder.add_node("preprocess_context", preprocess_context_node)
    graph_builder.add_node("context_chat", context_aware_node)
    graph_builder.add_node("tools", tool_node)
    
    # 设置顺序边：删除 -> 摘要 -> 预处理 -> 对话
    graph_builder.add_edge(START, "delete_messages")
    graph_builder.add_edge("delete_messages", "preprocess_context")
    graph_builder.add_edge("preprocess_context", "summarize")
    graph_builder.add_edge("summarize", "context_chat")
    
    # 设置条件边：对话 -> 工具 OR 结束
    graph_builder.add_conditional_edges(
        "context_chat",
        should_continue,
        {"tools": "tools", "end": END}
    )
    
    # 工具执行后回到对话节点（跳过预处理）
    graph_builder.add_edge("tools", "delete_messages")
    
    # 编译图（让LangGraph平台处理持久化）
    return graph_builder.compile()


if __name__ == "__main__":
    print("🎯 Context窗口管理演示")
    print("=" * 60)
    print("请使用 context_client.py 进行功能测试")
    print("python context_client.py")

# 创建可直接导入使用的图实例
app = create_context_chatbot()