# 原则2：掌控你的提示 (Prompt Control)

基于12-Factor Agents原则2实现的自定义Prompt控制功能。

## 🎯 核心特性

### 简化的混合参数传递
在同一个Graph中演示两种参数传递方式：

- **State传递**：`user_name`（核心业务数据）
- **Config传递**：`user_language`（用户配置）

### 多语言支持
- **中文**：`user_language: "zh"`
- **英文**：`user_language: "en"`  
- **法语**：`user_language: "fr"`

## 📁 文件结构

- `hybrid_chatbot.py` - 混合参数传递的Graph实现
- `hybrid_client.py` - 客户端调用示例
- `langgraph.json` - 部署配置文件

## 🚀 使用方法

### 1. 本地演示
```bash
python hybrid_chatbot.py
```

### 2. 服务器部署
```bash
langgraph up
```

### 3. 客户端测试
```bash
python hybrid_client.py
```

## 💡 核心原理

### 简化的参数分配
```python
# 通过Input传递（State）
input_data = {
    "messages": [...],
    "user_name": "张三"  # 业务核心数据
}

# 通过Config传递
config = {
    "configurable": {
        "user_language": "zh"  # 用户配置
    }
}
```

### 节点实现
```python
def simple_hybrid_node(state: HybridState, config: RunnableConfig):
    # 从State获取参数
    user_name = state.get("user_name", "用户")
    
    # 从Config获取参数
    configurable = config.get("configurable", {})
    user_language = configurable.get("user_language", "zh")
    
    # 使用ChatPromptTemplate格式化
    formatted_prompt = SIMPLE_PROMPT.format_messages(
        user_name=user_name,
        user_language=user_language,
        messages=state["messages"]
    )
```

## 🌟 关键优势

1. **完全控制Prompt**：不依赖框架黑盒，完全自定义系统提示
2. **灵活参数传递**：业务数据和配置参数分离管理
3. **动态行为调整**：相同业务逻辑可配置不同表现
4. **易于扩展维护**：新增配置无需修改核心逻辑

这个实现完美体现了12-Factor Agents的"掌控你的提示"原则！

## 原理分析

client中使用了langGraph的Sdk和langServer进行交互，调用了runClient的create接口，本质上就是请求了langServer的 background run接口(http://127.0.0.1:2025/threads/123e4567-e89b-12d3-a456-426614174000/runs)

由于LangGraph Server源码并未开源，此处只能推测/threads/123e4567-e89b-12d3-a456-426614174000/runs 接口内，将input （词典类型）转为 当前Graph对应的State类型，并通过graph 的invoke接口请求agent，所以 只要input 词典中的字段和结构化的State成员字段名对齐即可 通过State获取到对应字段的信息