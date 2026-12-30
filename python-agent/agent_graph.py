import os
import json
import requests
from dotenv import load_dotenv
from typing import TypedDict, Annotated
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages
from langgraph.checkpoint.memory import MemorySaver
from langchain_openai import ChatOpenAI
from langchain_core.tools import tool

load_dotenv()

# ========== 1. 定义工具 ==========
@tool
def get_weather(city: str) -> str:
    """查询指定城市的实时天气信息"""
    print(f"🤖 [工具执行] 正在请求高德: {city}")
    city_map = {
        '北京': '110000',
        '上海': '310000',
        '广州': '440100',
        '天津': '120000',
        '深圳': '440300',
        '杭州': '330100',
        '南京': '320100',
        '成都': '510100',
        '武汉': '420100',
        '西安': '610100'
    }
    adcode = city_map.get(city, '110000')
    amap_key = os.getenv("AMAP_API_KEY")
    url = f"https://restapi.amap.com/v3/weather/weatherInfo?key={amap_key}&city={adcode}"
    try:
        resp = requests.get(url)
        data = resp.json()
        if data.get('status') == '1' and data.get('lives'):
            live = data['lives'][0]
            return json.dumps({
                "city": live['city'],
                "weather": live['weather'],
                "temperature": live['temperature']
            }, ensure_ascii=False)
    except Exception:
        pass
    return json.dumps({"error": "查不到天气"}, ensure_ascii=False)


@tool
def calculate(expression: str) -> str:
    """执行数学计算。输入应该是一个合法的数学表达式，例如: '20+5' 或 '25*100'"""
    print(f"🧮 [工具执行] 正在计算: {expression}")
    try:
        allowed_chars = set("0123456789+-*/(). ")
        if not set(expression).issubset(allowed_chars):
            return "计算失败：包含非法字符"
        result = eval(expression)
        return str(result)
    except Exception as e:
        return f"计算失败: {e}"


@tool
def read_company_rules(query: str = "") -> str:
    """读取本地的公司请假和考勤制度文件。当用户询问公司制度、请假、考勤等问题时调用此工具。"""
    print("📄 [工具执行] 正在读取公司制度文件...")
    try:
        with open("rules.txt", "r", encoding="utf-8") as f:
            content = f.read()
        return content
    except FileNotFoundError:
        return "错误：找不到 rules.txt 文件，请确认它和代码在同一个目录下。"
    except Exception as e:
        return f"读取文件失败: {e}"
def chunk_text(text: str, chunk_size: int = 200, overlap: int = 50) -> list[str]:
    """把长文本按固定大小切成块，块与块之间保留一点重叠，避免语义被切断"""
    chunks = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start = end - overlap
    return chunks


@tool
def search_rules(query: str) -> str:
    """根据用户问题，在本地公司制度文档中检索最相关的片段。当用户询问公司制度、请假、考勤等问题时调用此工具。"""
    print(f"🔍 [工具执行] 正在检索公司制度，问题: {query}")
    try:
        with open("rules.txt", "r", encoding="utf-8") as f:
            full_text = f.read()
    except FileNotFoundError:
        return "错误：找不到 rules.txt 文件。"
    except Exception as e:
        return f"读取文件失败: {e}"

    chunks = chunk_text(full_text)

    # 最简单的关键词打分：问题里出现的词，在块里出现次数越多，分越高
    query_words = [w for w in query.strip().split() if w]
    scored = []
    for chunk in chunks:
        score = sum(chunk.count(word) for word in query_words)
        scored.append((score, chunk))

    scored.sort(key=lambda x: x[0], reverse=True)
    top_chunks = [chunk for score, chunk in scored[:3] if score > 0]

    if not top_chunks:
        return "没有检索到相关制度片段。"

    return "\n\n---\n\n".join(top_chunks)

# 把所有工具注册进去
tools = [get_weather, calculate, search_rules]

# ========== 2. 定义状态 ==========
class AgentState(TypedDict):
    messages: Annotated[list, add_messages]


# ========== 3. 初始化模型 ==========
model = ChatOpenAI(
    model="deepseek-v4.1-flash",
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url="https://new.fluapi.com/v1",
    temperature=0
).bind_tools(tools)


# ========== 4. 定义节点 ==========
def call_model(state: AgentState):
    print("🧠 [节点] 大模型正在思考...")
    response = model.invoke(state["messages"])
    return {"messages": [response]}


def call_tools(state: AgentState):
    print("🛠️ [节点] 开始执行工具...")
    last_message = state["messages"][-1]
    tool_messages = []
    for tool_call in last_message.tool_calls:
        if tool_call["name"] == "get_weather":
            result = get_weather.invoke(tool_call["args"])
        elif tool_call["name"] == "calculate":
            result = calculate.invoke(tool_call["args"])
        elif tool_call["name"] == "search_rules":
            result = search_rules.invoke(tool_call["args"])
        else:
            result = "未知工具"
        tool_messages.append({
            "role": "tool",
            "content": result,
            "tool_call_id": tool_call["id"]
        })
    return {"messages": tool_messages}


def should_continue(state: AgentState):
    last_message = state["messages"][-1]
    if last_message.tool_calls:
        return "continue"
    return "end"


# ========== 5. 构建图 ==========
workflow = StateGraph(AgentState)
workflow.add_node("agent", call_model)
workflow.add_node("tools", call_tools)
workflow.add_edge(START, "agent")
workflow.add_conditional_edges("agent", should_continue, {"continue": "tools", "end": END})
workflow.add_edge("tools", "agent")

memory = MemorySaver()
graph = workflow.compile(
    checkpointer=memory,
    interrupt_before=["tools"]
)


# ========== 6. 运行 ==========
config = {"configurable": {"thread_id": "default"}}

if __name__ == "__main__":
    print("💬 Agent 已启动！输入 '退出' 结束对话。\n")

    while True:
        user_input = input("👤 你: ")
        if user_input.strip() in ['退出', 'exit', 'quit']:
            print("👋 再见！")
            break
        if not user_input.strip():
            continue

        graph.invoke(
            {"messages": [{"role": "user", "content": user_input}]},
            config=config
        )

        state = graph.get_state(config)

        # 循环处理多次工具调用
        while state.next:
            print("\n⏸️ [图已暂停] 大模型准备调用以下工具:")
            last_message = state.values["messages"][-1]
            for tool_call in last_message.tool_calls:
                print(f"   -> 工具名: {tool_call['name']}，参数: {tool_call['args']}")

            user_approval = input("\n是否允许执行该工具？(y/n): ")

            if user_approval.lower() == 'y':
                print("\n✅ 人工批准！继续执行...\n")
                graph.invoke(None, config=config)
                state = graph.get_state(config)
            else:
                print("\n❌ 人工拒绝！终止本次任务。")
                break

        final_message = state.values["messages"][-1]
        if not final_message.tool_calls:
            print(f"\n🤖 Agent: {final_message.content}\n")