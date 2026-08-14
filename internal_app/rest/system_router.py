"""
REST API Router for System Metrics and Chaos Control.
"""

import os
import time
import psutil
from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from internal_app.db import get_internal_db, IncidentModel, HealingActionModel
from internal_app.schemas import SystemStatusResponse, ChaosControlPayload

router = APIRouter(prefix="/system", tags=["Internal - System & Chaos"])
START_TIME = time.time()


@router.get("/status", response_model=SystemStatusResponse)
async def get_system_status(db: Session = Depends(get_internal_db)):
    """Returns current system health, CPU/Memory telemetry, chaos status and incident stats."""
    cpu = psutil.cpu_percent(interval=None)
    memory = psutil.virtual_memory().percent
    chaos_enabled = os.getenv("CHAOS_ENABLED", "false").lower() == "true"
    
    active_incidents = db.query(IncidentModel).filter(IncidentModel.status.in_(["OPEN", "HEALING"])).count()
    healing_actions = db.query(HealingActionModel).count()

    return SystemStatusResponse(
        status="healthy",
        uptime_seconds=round(time.time() - START_TIME, 2),
        cpu_load_percent=cpu,
        memory_usage_percent=memory,
        chaos_enabled=chaos_enabled,
        active_incidents_count=active_incidents,
        total_healing_actions=healing_actions,
        timestamp=datetime.now(tz=timezone.utc),
    )


@router.post("/chaos/control")
async def update_chaos_control(payload: ChaosControlPayload):
    """Updates chaos engineering environment variables dynamically."""
    os.environ["CHAOS_ENABLED"] = str(payload.enabled).lower()
    os.environ["CHAOS_LATENCY_PROB"] = str(payload.latency_prob)
    os.environ["CHAOS_ERROR_500_PROB"] = str(payload.error_500_prob)
    os.environ["CHAOS_ERROR_504_PROB"] = str(payload.error_504_prob)

    return {
        "message": "Chaos configuration updated successfully",
        "chaos_enabled": payload.enabled,
        "latency_prob": payload.latency_prob,
        "error_500_prob": payload.error_500_prob,
        "error_504_prob": payload.error_504_prob,
    }
