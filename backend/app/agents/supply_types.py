"""Shared types and thought-logging helpers for the multi-agent supply swarm."""
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Awaitable, Callable

from app.engine.world import World
from app.llm.providers import LLMRouter
from app.services.google_maps import GoogleMapsService

Emit = Callable[[str, dict], Awaitable[None]]


@dataclass
class SwarmDeps:
    world: World
    llm: LLMRouter
    maps: GoogleMapsService
    emit: Emit


def make_thought(
    request_id: str | None,
    agent: str,
    role: str,
    phase: str,
    summary: str,
    reasoning: str,
    provider: str = "rules",
    model: str | None = None,
    status: str = "done",
    details: dict | None = None,
) -> dict:
    """Create a structured Agent Thinking Feed entry."""
    return {
        "id": f"TH-{uuid.uuid4().hex[:8]}",
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "request_id": request_id,
        "agent": agent,
        "role": role,
        "phase": phase,
        "summary": summary,
        "reasoning": reasoning,
        "provider": provider,
        "model": model,
        "status": status,
        "details": details or {},
    }


async def record_thought(deps: SwarmDeps, thought: dict) -> dict:
    """Persist thought in state and broadcast it over WebSocket."""
    deps.world.supply.add_thought(thought)
    await deps.emit("agent.thought", {"thought": thought})
    return thought
