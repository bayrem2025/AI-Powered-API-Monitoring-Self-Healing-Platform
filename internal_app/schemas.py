"""
Pydantic v2 schemas for the internal application.
"""

from datetime import datetime
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class IncidentSeverity(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class IncidentStatus(str, Enum):
    OPEN = "OPEN"
    HEALING = "HEALING"
    RESOLVED = "RESOLVED"
    IGNORED = "IGNORED"


class IncidentSchema(BaseModel):
    id: int
    title: str
    endpoint: str
    severity: IncidentSeverity
    status: IncidentStatus
    error_message: Optional[str] = None
    latency_ms: Optional[float] = None
    llm_explanation: Optional[str] = None
    llm_suggested_fix: Optional[str] = None
    created_at: datetime
    resolved_at: Optional[datetime] = None
    resolution_notes: Optional[str] = None

    model_config = {"from_attributes": True}


class LLMExplanationResponse(BaseModel):
    incident_id: int
    root_cause_analysis: str
    suggested_code_fix: str
    recommended_strategy: str
    developer_action_steps: list[str]
    provider: str



class IncidentCreatePayload(BaseModel):
    title: str = Field(..., min_length=3)
    endpoint: str = Field(..., min_length=1)
    severity: IncidentSeverity = IncidentSeverity.MEDIUM
    error_message: Optional[str] = None
    latency_ms: Optional[float] = None


class HealingActionPayload(BaseModel):
    strategy: str = Field(..., description="Self-healing strategy (e.g. auto_retry_backoff, circuit_breaker)")
    details: Optional[str] = None


class HealingActionSchema(BaseModel):
    id: int
    incident_id: int
    strategy: str
    status: str
    details: Optional[str] = None
    executed_at: datetime

    model_config = {"from_attributes": True}


class ChaosControlPayload(BaseModel):
    enabled: bool
    latency_prob: float = Field(0.20, ge=0.0, le=1.0)
    error_500_prob: float = Field(0.10, ge=0.0, le=1.0)
    error_504_prob: float = Field(0.05, ge=0.0, le=1.0)


class SystemStatusResponse(BaseModel):
    status: str
    uptime_seconds: float
    cpu_load_percent: float
    memory_usage_percent: float
    chaos_enabled: bool
    active_incidents_count: int
    total_healing_actions: int
    timestamp: datetime


class SettingSchema(BaseModel):
    key: str
    value: str
    description: Optional[str] = None
    updated_at: datetime

    model_config = {"from_attributes": True}


class SettingUpdatePayload(BaseModel):
    value: str
