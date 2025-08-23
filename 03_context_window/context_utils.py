"""
Context管理工具函数
提供消息过滤、压缩、Store操作等功能
"""

from typing import List, Dict, Any, Optional
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage, ToolMessage, SystemMessage
from langgraph.store.memory import InMemoryStore
import re
import uuid
from langchain_core.messages.utils import (
    trim_messages,
    count_tokens_approximately
)


class ContextManager:
    """Context管理器（窗口修剪+工具过滤，压缩由SummarizationNode处理）"""
    
    def __init__(self, window_size: int = 10, enable_tool_filtering: bool = True, enable_window_trim: bool = True):
        self.window_size = window_size
        self.enable_tool_filtering = enable_tool_filtering
        self.enable_window_trim = enable_window_trim
    
    def window_trim(self, messages: List[BaseMessage]) -> List[BaseMessage]:
        """
        使用官方trim_messages进行窗口修剪（基于消息条数的直接截断）
        
        Args:
            messages: 原始消息列表
            
        Returns:
            修剪后的消息列表
        """
        if not self.enable_window_trim:
            print(f"   ⏭️  窗口修剪已禁用，保持 {len(messages)} 条消息")
            return messages
            
        if len(messages) <= self.window_size:
            return messages
        
        # 使用官方trim_messages进行精确修剪
        try:
            # 基于消息数量的修剪，保留最近的消息
            trimmed_messages = trim_messages(
                messages,
                max_tokens=self.window_size,  # 这里用作消息数量限制
                token_counter=len,  # 使用len函数计算消息数量
                strategy="last",  # 保留最后的消息
                start_on="human",  # 确保从HumanMessage开始
                include_system=True,  # 保留SystemMessage
                allow_partial=False
            )
            
            print(f"   📏 窗口修剪: {len(messages)} -> {len(trimmed_messages)} 条消息")
            return trimmed_messages
            
        except Exception as e:
            print(f"   ⚠️  官方修剪失败，回退到简单策略: {e}")
            # 回退到简单的FIFO策略
            return messages[-self.window_size:]
    
    # 注意：压缩功能现在由SummarizationNode节点处理
    
    def filter_tool_messages(self, messages: List[BaseMessage], current_turn_start: int = None) -> List[BaseMessage]:
        """
        过滤工具调用消息
        - 保留当前轮次的工具调用
        - 过滤历史轮次的工具调用过程，但保留AI的总结
        """
        if current_turn_start is None:
            # 找到最后一个HumanMessage作为当前轮次开始
            current_turn_start = 0
            for i in range(len(messages) - 1, -1, -1):
                if isinstance(messages[i], HumanMessage):
                    current_turn_start = i
                    break
        
        filtered_messages = []
        
        for i, msg in enumerate(messages):
            if i >= current_turn_start:
                # 当前轮次：保留所有消息
                filtered_messages.append(msg)
            else:
                # 历史轮次：过滤工具调用，保留用户和AI消息
                if not isinstance(msg, ToolMessage) and not (
                    isinstance(msg, AIMessage) and hasattr(msg, 'tool_calls') and msg.tool_calls
                ):
                    filtered_messages.append(msg)
        
        return filtered_messages
    
    def filter_system_messages(self, messages: List[BaseMessage]) -> List[BaseMessage]:
        """过滤系统消息"""
        return [msg for msg in messages if msg.type != 'system']
    
    # 压缩相关方法已移除，现在由SummarizationNode处理
    
    def get_context_stats(self, messages: List[BaseMessage]) -> Dict[str, Any]:
        """获取Context统计信息"""
        stats = {
            "total_messages": len(messages),
            "user_messages": len([m for m in messages if isinstance(m, HumanMessage)]),
            "ai_messages": len([m for m in messages if isinstance(m, AIMessage)]),
            "tool_messages": len([m for m in messages if isinstance(m, ToolMessage)]),
            "system_messages": len([m for m in messages if isinstance(m, SystemMessage)]),
            "total_chars": sum(len(str(m.content)) for m in messages if hasattr(m, 'content')),
            "estimated_tokens": sum(len(str(m.content).split()) for m in messages if hasattr(m, 'content')),
        }
        return stats


class UserPreferenceStore:
    """用户偏好Store管理器"""
    
    def __init__(self, store):
        self.store = store
    
    async def save_sports_preference(self, user_name: str, sports: List[str]):
        """保存用户运动偏好"""
        namespace = ("user_preferences",)
        key = user_name

        # 获取现有偏好
        current_prefs_item = await self.store.aget(namespace, key)
        current_prefs_value = current_prefs_item.value.get("sports", []) if current_prefs_item is not None else []
        
        unique_sports={}
        current_prefs_value.extend(sports)
        unique_sports["sports"] = list(set(current_prefs_value))
        await self.store.aput(namespace, key, unique_sports)
        print(f"🏃 保存用户 {user_name} 的运动偏好: {sports}")
    
    async def load_sports_preference(self, user_name: str) -> List[str]:
        """加载用户运动偏好"""
        namespace = ("user_preferences",)
        key = user_name

        prefs = await self.store.aget(namespace, key)
        sports = prefs.value.get("sports", []) if prefs else []
        if sports:
            print(f"🏃 加载用户 {user_name} 的运动偏好: {sports}")
        return sports
    
    async def extract_and_save_sports(self, user_name: str, user_message: str):
        """从用户消息中提取并保存运动偏好"""
        # 简单的运动关键词提取
        sports_keywords = [
            "篮球", "足球", "游泳", "跑步", "网球", "羽毛球", "乒乓球", 
            "健身", "瑜伽", "登山", "骑行", "滑雪", "高尔夫",
            "basketball", "football", "swimming", "running", "tennis",
            "badminton", "ping pong", "gym", "yoga", "hiking", "cycling"
        ]
        
        found_sports = []
        message_lower = user_message.lower()
        
        for sport in sports_keywords:
            if sport in message_lower or sport.lower() in message_lower:
                found_sports.append(sport)
        
        if found_sports:
            # 去重并保存
            unique_sports = list(set(found_sports))
            await self.save_sports_preference(user_name, unique_sports)
            return unique_sports
        
        return []


def construct_context_enhanced_messages(base_msg: List[BaseMessage], 
                                       user_preferences: List[str] = None) -> List[BaseMessage]:
    """
    构造Context增强的messages列表
    将Context信息直接嵌入到messages中，避免在system prompt中重复
    """
    enhanced_messages = []
    
    # 1. 如果有用户偏好，作为系统消息
    if user_preferences:
        preferences_text = f"🏃 用户运动偏好: {', '.join(user_preferences)}"
        enhanced_messages.append(SystemMessage(content=preferences_text))
        print(f"   ✅ 添加用户偏好: {user_preferences}")
    
    # 2. 添加处理后的对话消息
    enhanced_messages.extend(base_msg)
    
    print(f"   📊 Context增强: {len(enhanced_messages)} 条消息 (原始: {len(base_msg)})")
    
    return enhanced_messages

def format_context_with_preferences(messages: List[BaseMessage], 
                                   user_preferences: List[str],
                                   context_summary: str = None) -> str:
    """
    格式化Context信息（已弃用，保留向后兼容）
    新版本直接使用 construct_context_enhanced_messages
    """
    print("⚠️  警告: format_context_with_preferences 已弃用，请使用 construct_context_enhanced_messages")
    
    context_parts = []
    
    # 添加历史摘要
    if context_summary:
        context_parts.append(f"**历史对话摘要**: {context_summary}")
    
    # 添加用户偏好
    if user_preferences:
        context_parts.append(f"**用户运动偏好**: {', '.join(user_preferences)}")
    
    return "\n\n".join(context_parts) if context_parts else "暂无上下文信息"


def print_messages(messages: List[BaseMessage], title: str = "Messages"):
    """
    打印消息列表，每个消息一行，方便调试查看处理效果
    
    Args:
        messages: 消息列表
        title: 打印标题
    """
    print(f"\n📋 {title} ({len(messages)} 条消息):")
    print("=" * 50)
    
    if not messages:
        print("   (空消息列表)")
        return
    
    for i, msg in enumerate(messages, 1):
        # 获取消息类型的简短名称
        msg_type = msg.__class__.__name__.replace("Message", "")

        # 安全地计算token数量，跳过RemoveMessage等特殊类型
        try:
            mas_token = count_tokens_approximately([msg])
        except (ValueError, Exception):
            mas_token = 0  # 对于无法计算token的消息类型，显示0
        
        # 获取消息内容（处理不同类型的content）
        if hasattr(msg, 'content'):
            if isinstance(msg.content, str):
                content = msg.content[:500] + "..." if len(msg.content) > 500 else msg.content
                content = content.replace('\n', ' ')  # 替换换行符为空格
            elif isinstance(msg.content, list):
                # 处理多模态内容
                content = f"[{len(msg.content)} items]"
            else:
                content = str(msg.content)
        elif hasattr(msg, 'id'):
            # 对于RemoveMessage等只有id的消息
            content = f"(remove id: {msg.id})"
        else:
            content = "(no content)"
        
        # 特殊处理工具调用
        tool_info = ""
        if hasattr(msg, 'tool_calls') and msg.tool_calls:
            tool_names = [tc.get('name', 'unknown') for tc in msg.tool_calls]
            tool_info = f" 🔧[{', '.join(tool_names)}]"
        elif hasattr(msg, 'tool_call_id') and msg.tool_call_id:
            tool_info = f" 🔧[id:{msg.tool_call_id[:8]}...]"
        
        # 显示token信息，对于0 token的消息类型不显示token数
        token_info = f" {mas_token} tokens" if mas_token > 0 else ""
        print(f"   {i:2d}. [{msg_type:6s}] {content}{tool_info}{token_info}")
    
    print("=" * 50)