"""
REST API Router for Incident Management & Self-Healing Actions.
"""

from datetime import datetime, timezone
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from internal_app.db import get_internal_db, IncidentModel, HealingActionModel
from internal_app.schemas import (
    IncidentSchema,
    IncidentCreatePayload,
    HealingActionSchema,
    HealingActionPayload,
)

router = APIRouter(prefix="/incidents", tags=["Internal - Incidents & Healing"])


@router.get("", response_model=List[IncidentSchema])
async def list_incidents(
    status: Optional[str] = Query(None, description="Filter by status (OPEN, HEALING, RESOLVED)"),
    db: Session = Depends(get_internal_db),
):
    """Retrieves all internal platform incidents."""
    query = db.query(IncidentModel)
    if status:
        query = query.filter(IncidentModel.status == status.upper())
    return query.order_by(IncidentModel.created_at.desc()).all()


@router.post("", response_model=IncidentSchema, status_code=201)
async def create_incident(payload: IncidentCreatePayload, db: Session = Depends(get_internal_db)):
    """Creates a new platform incident report manually or from an alert signal."""
    incident = IncidentModel(
        title=payload.title,
        endpoint=payload.endpoint,
        severity=payload.severity.value,
        status="OPEN",
        error_message=payload.error_message,
        latency_ms=payload.latency_ms,
        created_at=datetime.now(tz=timezone.utc),
    )
    db.add(incident)
    db.commit()
    db.refresh(incident)
    return incident


@router.get("/{incident_id}", response_model=IncidentSchema)
async def get_incident(incident_id: int, db: Session = Depends(get_internal_db)):
    """Fetches details of a specific incident."""
    incident = db.query(IncidentModel).filter(IncidentModel.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")
    return incident


@router.post("/{incident_id}/heal", response_model=HealingActionSchema)
async def trigger_self_healing(
    incident_id: int,
    payload: HealingActionPayload,
    db: Session = Depends(get_internal_db),
):
    """Triggers an automated self-healing action on an incident."""
    incident = db.query(IncidentModel).filter(IncidentModel.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")

    incident.status = "HEALING"
    
    action = HealingActionModel(
        incident_id=incident_id,
        strategy=payload.strategy,
        status="SUCCESS",
        details=payload.details or f"Automated strategy {payload.strategy} applied successfully.",
        executed_at=datetime.now(tz=timezone.utc),
    )
    db.add(action)
    
    # Auto-resolve incident upon healing success
    incident.status = "RESOLVED"
    incident.resolved_at = datetime.now(tz=timezone.utc)
    incident.resolution_notes = f"Self-healed with strategy: {payload.strategy}. {payload.details or ''}"

    db.commit()
    db.refresh(action)
    return action


from internal_app.llm_advisor import analyze_incident_with_llm
from internal_app.schemas import (
    IncidentSchema,
    IncidentCreatePayload,
    HealingActionSchema,
    HealingActionPayload,
    LLMExplanationResponse,
)


@router.post("/{incident_id}/explain", response_model=LLMExplanationResponse)
async def explain_incident_llm(incident_id: int, db: Session = Depends(get_internal_db)):
    """Queries LLM API to generate root-cause analysis & code fix suggestion for an incident."""
    incident = db.query(IncidentModel).filter(IncidentModel.id == incident_id).first()
    if not incident:
        raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")

    analysis = analyze_incident_with_llm(
        title=incident.title,
        endpoint=incident.endpoint,
        error_message=incident.error_message,
        latency_ms=incident.latency_ms,
        severity=incident.severity,
    )

    # Cache on Incident model
    incident.llm_explanation = analysis.get("root_cause_analysis", "")
    incident.llm_suggested_fix = analysis.get("suggested_code_fix", "")
    db.commit()

    return LLMExplanationResponse(
        incident_id=incident_id,
        root_cause_analysis=analysis.get("root_cause_analysis", "Analyse indisponible"),
        suggested_code_fix=analysis.get("suggested_code_fix", "# Aucun exemple de code disponible"),
        recommended_strategy=analysis.get("recommended_strategy", "auto_retry_backoff"),
        developer_action_steps=analysis.get("developer_action_steps", ["Inspecter les logs applicatifs"]),
        provider=analysis.get("provider", "LLM Advisor"),
    )


@router.get("/{incident_id}/actions", response_model=List[HealingActionSchema])
async def list_healing_actions(incident_id: int, db: Session = Depends(get_internal_db)):
    """Lists all healing action logs for a specific incident."""
    actions = db.query(HealingActionModel).filter(HealingActionModel.incident_id == incident_id).all()
    return actions

