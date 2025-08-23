# 原则3：掌控你的上下文窗口 (Context Window Management)

本项目基于12-Factor Agents原则3实现了Context Engineering（上下文工程）功能，并在原则2的基础上进行了扩展。

## 🎯 核心特性

### 上下文管理能力
- **窗口大小控制**：通过FIFO（先进先出）方式维护一个固定大小的消息窗口。
- **消息过滤**：智能地过滤工具调用历史，以减少token消耗。
- **上下文压缩**：将旧消息压缩成摘要，以保留重要信息。
- **跨对话存储**：持久化用户偏好，并在不同对话间恢复。

### 上下文维度
#### 持久化
- LongTime ： 通过Store获取 参考demo中用户的运动偏好
- ShortTime： Session内的Messages处理 均通过State实现

#### 处理手段
- 压缩：
    - 通过官方的SummarizationNode节点实现
- 截断：
    - 物理删除：从原始Messages中物理删除 通过RemoveMessage实现
    - 逻辑删除：在state中构造独立于原始消息的新key保存Trim结果，通过官方trim_messages工具实现
- 过滤：
    - 自定义了filter_tool_messages函数，根据message特点自定义过滤规则

### Context 配合Prompt模版构造理想的Prompt

### 工具集成
- **简易计算器**：`add_numbers(a, b)`工具用于演示如何过滤工具调用。
- **偏好提取**：自动识别并保存用户的运动偏好。
- **持久化存储**：使用官方的LangGraph Store API进行持久化。

## 📁 文件结构

- `context_chatbot.py` - 上下文管理的Graph实现。
- `context_client.py` - 用于演示和测试各种场景的客户端。
- `context_utils.py` - 上下文管理的工具函数。
- `langgraph.json` - 部署配置文件。

## 🚀 如何使用

### 1. 本地演示
在本地运行聊天机器人，请执行：
```bash
python context_chatbot.py
```

### 2. 服务器部署
将聊天机器人部署为服务，请使用：
```bash
langgraph up
```

### 3. 客户端测试
要测试聊天机器人的功能，请运行客户端：
```bash
python context_client.py
```

## 💡 核心实现原则

### 🚀 Token优化策略

#### 消除信息冗余
在传统设计中，上下文信息经常同时出现在系统提示和消息中，导致冗余。

**传统设计（冗余）：**
```python
# ❌ 传统设计（冗余）
system_prompt = "上下文信息: {context_info}"  # 包含历史摘要
messages = [...]  # 同时包含完整的历史记录
```

**优化设计（无冗余）：**
```python
# ✅ 优化设计（无冗余）
system_prompt = "你是一个专业的助手..."  # 只包含核心指令
enhanced_messages = [
    SystemMessage("历史摘要: ..."),  # 上下文直接嵌入到消息中
    SystemMessage("用户偏好: ..."),
    ...original_messages
]
```

### 上下文管理策略

#### 1. 窗口大小控制
```python
def apply_window_control(messages, window_size=10):
    if len(messages) <= window_size:
        return messages, None
    
    # 保留最新的消息
    recent_messages = messages[-window_size:]
    
    # 压缩旧消息
    old_messages = messages[:-window_size]
    summary = compress_messages(old_messages)
    
    return recent_messages, summary
```

#### 2. 工具消息过滤
```python
def filter_tool_messages(messages, current_turn_start):
    filtered = []
    for i, msg in enumerate(messages):
        if i >= current_turn_start:
            # 保留当前轮次的所有消息
            filtered.append(msg)
        elif not isinstance(msg, (ToolMessage, ToolCallMessage)):
            # 从历史轮次中过滤工具调用
            filtered.append(msg)
    return filtered
```

#### 3. 上下文增强消息构建
```python
def construct_context_enhanced_messages(processed_messages, user_preferences, context_summary):
    enhanced_messages = []
    
    # 将历史摘要作为SystemMessage添加
    if context_summary:
        enhanced_messages.append(SystemMessage(f"历史摘要: {context_summary}"))
    
    # 将用户偏好作为SystemMessage添加
    if user_preferences:
        enhanced_messages.append(SystemMessage(f"用户偏好: {user_preferences}"))
    
    # 添加处理后的对话
    enhanced_messages.extend(processed_messages)
    
    return enhanced_messages
```

#### 4. 跨对话存储
```python
# 保存用户偏好
await store.aput(("user_preferences", user_name), {"sports": sports})

# 加载用户偏好
prefs = await store.aget(("user_preferences", user_name))
```

### 状态设计
```python
class ContextAwareState(TypedDict):
    messages: Annotated[list, add_messages]
    user_name: Optional[str]
    # 上下文管理变量
    context_window_size: Optional[int]     # 窗口大小
    enable_tool_filtering: Optional[bool]  # 启用工具过滤
    enable_compression: Optional[bool]     # 启用压缩
    context_summary: Optional[str]         # 历史摘要
```

## 🎪 演示场景

### 场景1：窗口大小控制
- **目标**：演示FIFO窗口管理。
- **测试**：模拟一个长对话，观察旧消息如何被移除和压缩。
- **配置**：`context_window_size=3`（一个小窗口，便于观察）。

### 场景2：工具调用过滤
- **目标**：展示工具消息的智能过滤。
- **测试**：执行多次数学计算，观察历史工具调用如何被过滤。
- **效果**：保留当前的工具调用，而历史的工具处理过程则被过滤掉。

### 场景3：上下文压缩
- **目标**：演示消息压缩机制。
- **测试**：当超过阈值时，会自动生成摘要。
- **策略**：从用户和AI的对话中提取关键信息。

### 场景4：跨对话存储
- **目标**：展示用户偏好的持久化。
- **测试流程**：
  1. **对话1**：用户提到“我喜欢篮球和游泳”。
  2. Store自动保存用户的运动偏好。
  3. **对话2**：在一个新线程中自动加载偏好。
  4. AI根据偏好提供个性化建议。

## 🔧 技术实现

### 官方工具集成
```python
from langgraph.checkpoint.memory import MemorySaver
from langgraph.store.memory import InMemoryStore

# 使用官方内存管理
checkpointer = MemorySaver()
store = InMemoryStore()

# 编译图
graph = builder.compile(
    checkpointer=checkpointer,
    store=store
)
```

### 上下文处理流程
1. **消息预处理**：应用过滤和窗口控制。
2. **偏好加载**：从Store加载历史用户偏好。
3. **偏好提取**：在当前消息中识别新的偏好。
4. **上下文格式化**：整合历史摘要、偏好和当前对话。
5. **提示增强**：将上下文信息注入系统提示。
6. **工具处理**：执行工具调用并管理消息。
7. **状态更新**：保存新的上下文状态。

## 🌟 关键优势

1. **消除冗余**：避免在系统提示和消息中重复上下文信息。
2. **Token效率**：通过过滤、压缩和去重，显著减少token使用。
3. **信息密度**：优化上下文结构，为LLM提供最相关的信息。
4. **持久化记忆**：在不同对话间保持用户偏好和上下文。
5. **灵活配置**：支持动态调整上下文管理策略。
6. **工具感知**：智能处理工具调用对上下文的影响。
7. **结构化上下文**：使用`SystemMessage`有序地组织上下文信息。

## 📊 上下文统计
运行时会显示详细的上下文统计信息：
- 总消息数、用户消息数、AI消息数和工具消息数。
- 总字符数、过滤效果和压缩率。
- Store操作日志和偏好变更记录。

此实现完美体现了12-Factor Agents的“掌控你的上下文窗口”原则，将上下文工程（Context Engineering）作为一门正式的工程学科来处理！