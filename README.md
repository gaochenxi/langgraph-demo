# LangGraph ChatBot Demo

基于12-Factor Agents原则构建的LangGraph聊天机器人示例。

## 文件结构

- `chatbot_graph.py` - Graph定义文件，用于LangSmith调试和部署
- `chatbot_client.py` - 客户端文件，通过LangGraphClient调用LangServer
- `simple_chatbot.py` - 原始单文件版本（本地直接运行）

## 使用方法

### 1. 直接本地运行
```bash
python simple_chatbot.py
```

### 2. LangSmith调试
```python
from chatbot_graph import chatbot_graph

# 直接使用图进行调试
result = chatbot_graph.invoke({"messages": [HumanMessage(content="Hello")]})
```

### 3. 通过LangServer部署使用

#### 启动LangServer
```bash
# 部署图到LangServer
langgraph up --config langgraph.json
```

#### 使用客户端连接
```bash
python chatbot_client.py
```

## 环境变量

确保设置以下环境变量：
- `ANTHROPIC_API_KEY` - Anthropic API密钥
- `LANGSMITH_API_KEY` - LangSmith API密钥（可选，用于追踪）

## 下一步

基于12-Factor Agents原则，可以继续实现：
- 自定义Prompt控制（原则2）
- Context窗口管理（原则3）
- 工具调用机制（原则4）
- 暂停/恢复功能（原则6）# langgraph-demo
# langgraph-demo
# langgraph-demo
# langgraph-demo
# langgraph-demo
