import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from agent_graph import graph
from fastapi.responses import StreamingResponse
import json
import asyncio

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

class ChatRequest(BaseModel):
    message: str
    session_id: str = "default"

class ApproveRequest(BaseModel):
    approved: bool
    session_id: str = "default"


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
    session_config = {"configurable": {"thread_id": req.session_id}}
    graph.invoke(
        {"messages": [{"role": "user", "content": req.message}]},
        config=session_config
    )

    state = graph.get_state(session_config)

    # 如果暂停在工具前，不自动批准，返回审批信息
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
    session_config = {"configurable": {"thread_id": req.session_id}}

    state = graph.get_state(session_config)

    if not state.next:
        # 没有暂停点，直接返回当前最后一条消息
        final_message = state.values["messages"][-1]
        return {
            "reply": final_message.content,
            "need_approval": False,
            "tool_calls": []
        }

    if not req.approved:
        # 拒绝：直接返回拒绝信息，不继续 invoke
        return {
            "reply": "已拒绝执行该工具。",
            "need_approval": False,
            "tool_calls": []
        }

    # 批准：从断点继续跑
    graph.invoke(None, config=session_config)
    state = graph.get_state(session_config)

    # 如果又停在下一个工具前，仍然返回审批信息（普通 JSON）
    if state.next:
        return {
            "reply": None,
            "need_approval": True,
            "tool_calls": extract_tool_info(state)
        }

    final_message = state.values["messages"][-1]
    text = final_message.content or ""
    async def event_generator():
        for char in text:
            yield json.dumps({"delta": char}, ensure_ascii=False) + "\n"
            await asyncio.sleep(0.02)
    return StreamingResponse(event_generator(), media_type="application/x-ndjson")