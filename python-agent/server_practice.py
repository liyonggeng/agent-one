from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from agent_graph import graph, config
   



app=FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
class ChatRequest(BaseModel):
    message: str    
class AppResponse(BaseModel):
    approved: bool
def extract_tool_info(state):
    """从暂停状态里提取工具名和参数"""
    last_message = state.values["messages"][-1]
    tool_calls = getattr(last_message, "tool_calls", None) or []
    return [
        {"name": tc["name"], "args": tc["args"]}
        for tc in tool_calls
    ]
@app.post("/api/chat")
async def chat(req: ChatRequest):
    graph.invoke(
        {"messages": [{"role": "user", "content": req.message}]},
        config=config
    )
    state = graph.get_state(config)
    if state.next:
        return {
            "reply": None,
            "need_approval": True,
            "tool_calls": extract_tool_info(state)
        }
        
    final_message = state.values["messages"][-1]
    return {
        "reply": final_message.content,
        "need_approval": False,
        "tool_calls": []
    }

@app.post("/api/approve")
async def approve(req: ApproveRequest):
state = graph.get_state(config)
if not state.next:
    final_message = state.values["messages"][-1]
    return {
        "reply": final_message.content,
        "need_approval": False,
        "tool_calls": []
    }
    if not req.approved:
        return {
            "reply": "审批被拒绝",
            "need_approval": False,
            "tool_calls": []
        }
graph.invoke(None, config=config)
state = graph.get_state(config)
if state.next:
    return {
        "reply": None,
        "need_approval": True,
        "tool_calls": extract_tool_info(state)
    }
final_message = state.values["messages"][-1]
return {
    "reply": final_message.content,
    "need_approval": False,
    "tool_calls": []
    }
