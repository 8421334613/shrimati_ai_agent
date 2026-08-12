"""
api.py — KANIX AI API Base Server (FastAPI)

Provides REST endpoints and WebSockets for external Web, Desktop, Mobile, and IoT integrations.
"""

import json
import os
import sys
import psutil
import asyncio
from pathlib import Path
from typing import Dict, Any, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent

BASE_DIR = get_base_dir()
sys.path.insert(0, str(BASE_DIR))

from memory.memory_manager import load_memory, update_memory
from memory.config_manager import get_gemini_key, is_configured
from memory.vector_memory import add_to_vector_memory, search_vector_memory, get_rag_context
from core.smart_router import route_llm_query

# Import action modules
from actions.open_app import open_app
from actions.weather_report import weather_action
from actions.browser_control import browser_control
from actions.file_controller import file_controller
from actions.send_message import send_message
from actions.reminder import reminder
from actions.youtube_video import youtube_video
from actions.file_processor import file_processor
from actions.computer_settings import computer_settings
from actions.desktop import desktop_control
from actions.code_helper import code_helper
from actions.dev_agent import dev_agent
from actions.web_search import web_search as web_search_action
from actions.computer_control import computer_control
from actions.game_updater import game_updater
from actions.flight_finder import flight_finder
from actions.train_agent import train_agent
from actions.gesture_control import gesture_control
from actions.telegram_bot import telegram_bot, execute_remote_command
from actions.rag_doc_agent import rag_doc_agent
from actions.code_scanner_agent import code_scanner_agent
from actions.calendar_agent import calendar_agent
from actions.morning_briefing import morning_briefing
from actions.media_smart_home import media_smart_home
from actions.job_apply_agent import job_apply_agent
from agent.swarm import run_agent_swarm

from fastapi.responses import HTMLResponse

app = FastAPI(
    title="KANIX AI API BASE",
    description="Cross-Platform Personal AI Assistant REST & WebSocket API Engine",
    version="1.2.0"
)

# Allow CORS for frontends (React, Next.js, Flutter, Chrome Extension)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    prompt: str
    stream: Optional[bool] = False


class ActionExecuteRequest(BaseModel):
    action_name: str
    parameters: Dict[str, Any] = {}


class MemoryUpdateRequest(BaseModel):
    category: str
    key: str
    value: str


class RemoteCommandRequest(BaseModel):
    command: str


class SummarizeWebpageRequest(BaseModel):
    url: str
    content: str


class RAGQueryRequest(BaseModel):
    query: str
    file_path: Optional[str] = None


@app.get("/")
def root():
    return {
        "status": "online",
        "service": "KANIX AI API BASE",
        "version": "1.2.0",
        "dashboard_url": "/dashboard",
        "docs_url": "/docs"
    }


@app.get("/dashboard", response_class=HTMLResponse)
def get_dashboard():
    dashboard_path = BASE_DIR / "web_dashboard" / "index.html"
    if dashboard_path.exists():
        return HTMLResponse(content=dashboard_path.read_text(encoding="utf-8"))
    return HTMLResponse(content="<h1>KANIX Dashboard file not found</h1>")


@app.get("/health")
def health_check():
    cpu = psutil.cpu_percent()
    mem = psutil.virtual_memory().percent
    configured = is_configured()
    return {
        "status": "healthy",
        "system_metrics": {
            "cpu_usage_pct": cpu,
            "memory_usage_pct": mem
        },
        "api_configured": configured
    }


@app.get("/api/v1/memory")
def get_memory():
    return {
        "status": "ok",
        "memory": load_memory()
    }


@app.post("/api/v1/memory")
def add_memory(req: MemoryUpdateRequest):
    update_memory({req.category: {req.key: {"value": req.value}}})
    add_to_vector_memory(f"{req.category} {req.key}: {req.value}", source="user_memory")
    return {
        "status": "ok",
        "message": f"Saved memory for {req.category}/{req.key}"
    }


@app.post("/api/v1/remote_command")
def remote_command_endpoint(req: RemoteCommandRequest):
    res = execute_remote_command(req.command)
    return {"status": "ok", "command": req.command, "result": res}


@app.post("/api/v1/summarize_webpage")
def summarize_webpage(req: SummarizeWebpageRequest):
    prompt = f"Summarize the following webpage content from '{req.url}':\n\n{req.content[:4000]}"
    res = route_llm_query(prompt)
    return {"status": "ok", "url": req.url, "summary": res.get("text", "")}


@app.get("/api/v1/briefing")
def get_morning_briefing_endpoint(city: str = "Mumbai"):
    res = morning_briefing({"city": city})
    return {"status": "ok", "briefing": res}


@app.post("/api/v1/rag/query")
def rag_query_endpoint(req: RAGQueryRequest):
    res = rag_doc_agent({"action": "query", "question": req.query, "file_path": req.file_path})
    return {"status": "ok", "result": res}


@app.post("/api/v1/actions/execute")
def execute_action(req: ActionExecuteRequest):
    name = req.action_name
    params = req.parameters

    action_map = {
        "open_app": lambda: open_app(parameters=params),
        "weather_report": lambda: weather_action(parameters=params),
        "browser_control": lambda: browser_control(parameters=params),
        "file_controller": lambda: file_controller(parameters=params),
        "send_message": lambda: send_message(parameters=params),
        "reminder": lambda: reminder(parameters=params),
        "youtube_video": lambda: youtube_video(parameters=params),
        "file_processor": lambda: file_processor(parameters=params),
        "computer_settings": lambda: computer_settings(parameters=params),
        "desktop_control": lambda: desktop_control(parameters=params),
        "code_helper": lambda: code_helper(parameters=params),
        "dev_agent": lambda: dev_agent(parameters=params),
        "web_search": lambda: web_search_action(parameters=params),
        "computer_control": lambda: computer_control(parameters=params),
        "game_updater": lambda: game_updater(parameters=params),
        "flight_finder": lambda: flight_finder(parameters=params),
        "train_agent": lambda: train_agent(parameters=params),
        "gesture_control": lambda: gesture_control(parameters=params),
        "telegram_bot": lambda: telegram_bot(parameters=params),
        "rag_doc_agent": lambda: rag_doc_agent(parameters=params),
        "code_scanner": lambda: code_scanner_agent(parameters=params),
        "calendar_agent": lambda: calendar_agent(parameters=params),
        "morning_briefing": lambda: morning_briefing(parameters=params),
        "media_smart_home": lambda: media_smart_home(parameters=params),
        "job_apply_agent": lambda: job_apply_agent(parameters=params),
        "swarm_agent": lambda: run_agent_swarm(params.get("goal", "")),
    }

    if name not in action_map:
        raise HTTPException(status_code=400, detail=f"Unknown action: {name}")

    try:
        result = action_map[name]()
        return {
            "status": "ok",
            "action": name,
            "result": result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Action '{name}' failed: {str(e)}")


@app.post("/api/v1/chat")
async def chat_endpoint(req: ChatRequest):
    try:
        rag_ctx = get_rag_context(req.prompt)
        res = route_llm_query(req.prompt, system_prompt=rag_ctx)
        return {
            "status": "ok",
            "prompt": req.prompt,
            "provider": res.get("provider"),
            "response": res.get("text", "")
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"AI generation failed: {str(e)}")


@app.websocket("/ws/chat")
async def websocket_chat(websocket: WebSocket):
    await websocket.accept()
    await websocket.send_json({"type": "info", "message": "KANIX WebSocket Connected"})

    try:
        while True:
            data = await websocket.receive_text()
            try:
                msg_json = json.loads(data)
                prompt = msg_json.get("prompt", data)
            except Exception:
                prompt = data

            rag_ctx = get_rag_context(prompt)
            res = route_llm_query(prompt, system_prompt=rag_ctx)

            await websocket.send_json({
                "type": "response",
                "provider": res.get("provider"),
                "text": res.get("text", "")
            })

    except WebSocketDisconnect:
        print("[WebSocket] Client disconnected")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="0.0.0.0", port=8000, reload=True)
