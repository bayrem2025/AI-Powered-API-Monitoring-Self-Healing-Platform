"""
Strawberry GraphQL Schema for internal_app.
Provides Queries and Mutations for system health, incidents, self-healing actions, and settings.
"""

import os
import time
import psutil
from datetime import datetime, timezone
from typing import List, Optional
import strawberry
from sqlalchemy.orm import Session

from internal_app.db import SessionLocalInternal, IncidentModel, HealingActionModel, PlatformSettingsModel


@strawberry.type
class SystemHealthType:
    status: str
    uptime_seconds: float
    cpu_load_percent: float
    memory_usage_percent: float
    chaos_enabled: bool
    active_incidents_count: int
    total_healing_actions: int
    timestamp: str


@strawberry.type
class IncidentType:
    id: int
    title: str
    endpoint: str
    severity: str
    status: str
    error_message: Optional[str]
    latency_ms: Optional[float]
    created_at: str
    resolved_at: Optional[str]
    resolution_notes: Optional[str]


@strawberry.type
class HealingActionType:
    id: int
    incident_id: int
    strategy: str
    status: str
    details: Optional[str]
    executed_at: str


@strawberry.type
class PlatformSettingType:
    key: str
    value: str
    description: Optional[str]
    updated_at: str


@strawberry.type
class Query:
    @strawberry.field
    def system_health(self) -> SystemHealthType:
        db = SessionLocalInternal()
        try:
            active_count = db.query(IncidentModel).filter(IncidentModel.status.in_(["OPEN", "HEALING"])).count()
            healing_count = db.query(HealingActionModel).count()
        finally:
            db.close()

        chaos_enabled = os.getenv("CHAOS_ENABLED", "false").lower() == "true"
        return SystemHealthType(
            status="healthy",
            uptime_seconds=round(time.time() - float(os.getenv("APP_START_TIME", str(time.time()))), 2),
            cpu_load_percent=psutil.cpu_percent(interval=None),
            memory_usage_percent=psutil.virtual_memory().percent,
            chaos_enabled=chaos_enabled,
            active_incidents_count=active_count,
            total_healing_actions=healing_count,
            timestamp=datetime.now(tz=timezone.utc).isoformat(),
        )

    @strawberry.field
    def incidents(self, status: Optional[str] = None) -> List[IncidentType]:
        db = SessionLocalInternal()
        try:
            query = db.query(IncidentModel)
            if status:
                query = query.filter(IncidentModel.status == status.upper())
            items = query.order_by(IncidentModel.created_at.desc()).all()
            return [
                IncidentType(
                    id=item.id,
                    title=item.title,
                    endpoint=item.endpoint,
                    severity=item.severity,
                    status=item.status,
                    error_message=item.error_message,
                    latency_ms=item.latency_ms,
                    created_at=item.created_at.isoformat() if item.created_at else "",
                    resolved_at=item.resolved_at.isoformat() if item.resolved_at else None,
                    resolution_notes=item.resolution_notes,
                )
                for item in items
            ]
        finally:
            db.close()

    @strawberry.field
    def incident(self, id: int) -> Optional[IncidentType]:
        db = SessionLocalInternal()
        try:
            item = db.query(IncidentModel).filter(IncidentModel.id == id).first()
            if not item:
                return None
            return IncidentType(
                id=item.id,
                title=item.title,
                endpoint=item.endpoint,
                severity=item.severity,
                status=item.status,
                error_message=item.error_message,
                latency_ms=item.latency_ms,
                created_at=item.created_at.isoformat() if item.created_at else "",
                resolved_at=item.resolved_at.isoformat() if item.resolved_at else None,
                resolution_notes=item.resolution_notes,
            )
        finally:
            db.close()

    @strawberry.field
    def healing_actions(self, incident_id: Optional[int] = None) -> List[HealingActionType]:
        db = SessionLocalInternal()
        try:
            query = db.query(HealingActionModel)
            if incident_id is not None:
                query = query.filter(HealingActionModel.incident_id == incident_id)
            items = query.order_by(HealingActionModel.executed_at.desc()).all()
            return [
                HealingActionType(
                    id=item.id,
                    incident_id=item.incident_id,
                    strategy=item.strategy,
                    status=item.status,
                    details=item.details,
                    executed_at=item.executed_at.isoformat() if item.executed_at else "",
                )
                for item in items
            ]
        finally:
            db.close()

    @strawberry.field
    def platform_settings(self) -> List[PlatformSettingType]:
        db = SessionLocalInternal()
        try:
            items = db.query(PlatformSettingsModel).all()
            return [
                PlatformSettingType(
                    key=item.key,
                    value=item.value,
                    description=item.description,
                    updated_at=item.updated_at.isoformat() if item.updated_at else "",
                )
                for item in items
            ]
        finally:
            db.close()


from internal_app.llm_advisor import analyze_incident_with_llm


@strawberry.type
class LLMExplanationType:
    incident_id: int
    root_cause_analysis: str
    suggested_code_fix: str
    recommended_strategy: str
    provider: str


@strawberry.type
class Mutation:
    @strawberry.mutation
    def trigger_self_healing(self, incident_id: int, strategy: str, details: Optional[str] = None) -> HealingActionType:
        db = SessionLocalInternal()
        try:
            incident = db.query(IncidentModel).filter(IncidentModel.id == incident_id).first()
            if not incident:
                raise ValueError(f"Incident {incident_id} not found")

            incident.status = "RESOLVED"
            incident.resolved_at = datetime.now(tz=timezone.utc)
            incident.resolution_notes = f"GraphQL Healed with strategy: {strategy}. {details or ''}"

            action = HealingActionModel(
                incident_id=incident_id,
                strategy=strategy,
                status="SUCCESS",
                details=details or f"GraphQL Self-healing strategy {strategy} executed.",
                executed_at=datetime.now(tz=timezone.utc),
            )
            db.add(action)
            db.commit()
            db.refresh(action)

            return HealingActionType(
                id=action.id,
                incident_id=action.incident_id,
                strategy=action.strategy,
                status=action.status,
                details=action.details,
                executed_at=action.executed_at.isoformat(),
            )
        finally:
            db.close()

    @strawberry.mutation
    def explain_incident_with_llm(self, incident_id: int) -> Optional[LLMExplanationType]:
        db = SessionLocalInternal()
        try:
            incident = db.query(IncidentModel).filter(IncidentModel.id == incident_id).first()
            if not incident:
                return None
            analysis = analyze_incident_with_llm(
                title=incident.title,
                endpoint=incident.endpoint,
                error_message=incident.error_message,
                latency_ms=incident.latency_ms,
                severity=incident.severity,
            )
            incident.llm_explanation = analysis.get("root_cause_analysis", "")
            incident.llm_suggested_fix = analysis.get("suggested_code_fix", "")
            db.commit()

            return LLMExplanationType(
                incident_id=incident_id,
                root_cause_analysis=analysis.get("root_cause_analysis", ""),
                suggested_code_fix=analysis.get("suggested_code_fix", ""),
                recommended_strategy=analysis.get("recommended_strategy", "auto_retry_backoff"),
                provider=analysis.get("provider", "Tokensmix / OpenAI API"),
            )
        finally:
            db.close()

    @strawberry.mutation
    def toggle_chaos(self, enabled: bool, latency_prob: float = 0.20, error500_prob: float = 0.10) -> bool:
        os.environ["CHAOS_ENABLED"] = str(enabled).lower()
        os.environ["CHAOS_LATENCY_PROB"] = str(latency_prob)
        os.environ["CHAOS_ERROR_500_PROB"] = str(error500_prob)
        return enabled

    @strawberry.mutation
    def update_setting(self, key: str, value: str) -> Optional[PlatformSettingType]:
        db = SessionLocalInternal()
        try:
            item = db.query(PlatformSettingsModel).filter(PlatformSettingsModel.key == key).first()
            if not item:
                return None
            item.value = value
            item.updated_at = datetime.now(tz=timezone.utc)
            db.commit()
            db.refresh(item)
            return PlatformSettingType(
                key=item.key,
                value=item.value,
                description=item.description,
                updated_at=item.updated_at.isoformat(),
            )
        finally:
            db.close()


schema = strawberry.Schema(query=Query, mutation=Mutation)

