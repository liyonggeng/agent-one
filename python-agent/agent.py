import os
import json
import requests
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

# 初始化客户端
client = OpenAI(
    api_key=os.getenv("DEEPSEEK_API_KEY"),
    base_url="https://new.fluapi.com/v1"
)

# 定义工具
def get_weather(city: str) -> str:
    print(f"🤖 [后端接管] 正在向高德请求真实天气: {city}")
    city_map = {'北京': '110000', '上海': '310000', '广州': '440100', '天津': '120000'}
    adcode = city_map.get(city, '110000')
    amap_key = os.getenv("AMAP_API_KEY")
    url = f"https://restapi.amap.com/v3/weather/weatherInfo?key={amap_key}&city={adcode}"
    
    try:
        response = requests.get(url)
        data = response.json()
        if data.get('status') == '1' and data.get('lives'):
            live = data['lives'][0]
            return json.dumps({
                "city": live['city'],
                "weather": live['weather'],
                "temperature": live['temperature']
            }, ensure_ascii=False)
        return json.dumps({"error": "高德查不到天气"}, ensure_ascii=False)
    except Exception as e:
        return json.dumps({"error": "网络请求失败"}, ensure_ascii=False)

# 工具说明书
tools = [
    {
        "type": "function",
        "function": {
            "name": "get_weather",
            "description": "查询指定城市的实时天气信息",
            "parameters": {
                "type": "object",
                "properties": {
                    "city": {"type": "string", "description": "城市名称，例如：北京、上海"}
                },
                "required": ["city"],
            },
        },
    }
]

# 🌟 核心升级：全局备忘录
messages = []

def run_agent(user_input: str):
    # 1. 把用户输入塞进备忘录
    messages.append({"role": "user", "content": user_input})
    
    max_steps = 5
    step = 0
    
    while step < max_steps:
        step += 1
        print(f"  [后台] 第 {step} 次请求模型...")
        
        response = client.chat.completions.create(
            model="deepseek-v4.1-flash",
            messages=messages,
            tools=tools,
            tool_choice="auto"
        )
        
        message = response.choices[0].message
        messages.append(message)
        
        if message.tool_calls:
            for tool_call in message.tool_calls:
                func_name = tool_call.function.name
                args = json.loads(tool_call.function.arguments)
                
                print(f"  🧠 模型决定调用: {func_name}，参数: {args}")
                result = ""
                if func_name == "get_weather":
                    result = get_weather(args.get("city", ""))
                
                print(f"  ✅ 工具执行结果: {result}")
                messages.append({
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "content": result
                })
        else:
            print(f"\n🤖 Agent: {message.content}\n")
            break

# 🌟 核心升级：无限循环
print("💬 Agent 已启动！输入 '退出' 结束对话。\n")

while True:
    user_input = input("👤 你: ")
    
    # 退出条件
    if user_input.strip() in ['退出', 'exit', 'quit']:
        print("👋 再见！")
        break
    
    if not user_input.strip():
        continue
        
    run_agent(user_input)