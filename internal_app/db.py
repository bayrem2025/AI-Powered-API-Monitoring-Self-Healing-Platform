"""
Database layer for internal_app using SQLAlchemy and SQLite.
"""

import os
from datetime import datetime, timezone
from typing import Generator

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, String, Text, create_engine, text
from sqlalchemy.orm import declarative_base, sessionmaker

from internal_app.config import DATABASE_URL

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocalInternal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
BaseInternal = declarative_base()


class IncidentModel(BaseInternal):
    __tablename__ = "internal_incidents"

    id = Column(Integer, primary_key=True, index=True)
    title = Column(String(200), nullable=False)
    endpoint = Column(String(200), nullable=False)
    severity = Column(String(50), default="MEDIUM")  # LOW, MEDIUM, HIGH, CRITICAL
    status = Column(String(50), default="OPEN")      # OPEN, HEALING, RESOLVED, IGNORED
    error_message = Column(Text, nullable=True)
    latency_ms = Column(Float, nullable=True)
    llm_explanation = Column(Text, nullable=True)
    llm_suggested_fix = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolution_notes = Column(Text, nullable=True)


class HealingActionModel(BaseInternal):
    __tablename__ = "internal_healing_actions"

    id = Column(Integer, primary_key=True, index=True)
    incident_id = Column(Integer, nullable=False)
    strategy = Column(String(100), nullable=False) # auto_retry_backoff, circuit_breaker, cache_fallback, rate_limit_adjust
    status = Column(String(50), default="SUCCESS")   # SUCCESS, FAILED, IN_PROGRESS
    details = Column(Text, nullable=True)
    executed_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class PlatformSettingsModel(BaseInternal):
    __tablename__ = "internal_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(100), unique=True, nullable=False)
    value = Column(String(255), nullable=False)
    description = Column(String(255), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


def _apply_migrations(connection):
    """Apply lightweight inline ALTER TABLE migrations for schema evolution."""
    cursor = connection.execute(text("PRAGMA table_info(internal_incidents)"))
    existing_columns = {row[1] for row in cursor.fetchall()}

    migrations = [
        ("llm_explanation",   "ALTER TABLE internal_incidents ADD COLUMN llm_explanation TEXT"),
        ("llm_suggested_fix", "ALTER TABLE internal_incidents ADD COLUMN llm_suggested_fix TEXT"),
    ]
    for col_name, ddl in migrations:
        if col_name not in existing_columns:
            connection.execute(text(ddl))
            connection.commit()


def init_internal_db():
    BaseInternal.metadata.create_all(bind=engine)

    # Run inline migrations for existing databases
    with engine.connect() as conn:
        _apply_migrations(conn)

    db = SessionLocalInternal()
    try:
        # Seed default settings if empty
        if db.query(PlatformSettingsModel).count() == 0:
            defaults = [
                PlatformSettingsModel(key="alert_threshold_ms", value="500", description="Threshold in ms for latency alerts"),
                PlatformSettingsModel(key="auto_healing_enabled", value="true", description="Enable automated self-healing actions"),
                PlatformSettingsModel(key="chaos_override", value="false", description="Force chaos disable across platform"),
                PlatformSettingsModel(key="ml_confidence_min", value="0.85", description="Minimum ML anomaly confidence to trigger healing"),
                PlatformSettingsModel(key="llm_api_key", value="sk-tm-0oGu6MQWNedMWOQdn9jP8lVkS9xYIQnmF5TPvXWfCykqMlwY", description="Tokensmix / OpenAI LLM API Key"),
            ]
            db.add_all(defaults)
            db.commit()

        # Seed sample incidents if empty
        if db.query(IncidentModel).count() == 0:
            sample_incidents = [
                IncidentModel(
                    title="High Latency Spike on /checkout",
                    endpoint="/checkout",
                    severity="HIGH",
                    status="HEALING",
                    error_message="HTTP 504 Gateway Timeout (Latency > 2.5s)",
                    latency_ms=2750.0,
                ),
                IncidentModel(
                    title="Unexpected 500 Server Error on /users",
                    endpoint="/users",
                    severity="CRITICAL",
                    status="RESOLVED",
                    error_message="Internal Server Error injected by chaos decorator",
                    latency_ms=120.0,
                    resolution_notes="Auto-restarted background process and flushed cache.",
                ),
                IncidentModel(
                    title="GraphQL Expensive Query Detected",
                    endpoint="/graphql",
                    severity="MEDIUM",
                    status="OPEN",
                    error_message="Estimated cost 45 (threshold 30)",
                    latency_ms=1850.0,
                )
            ]
            db.add_all(sample_incidents)
            db.commit()
    finally:
        db.close()



def get_internal_db() -> Generator:
    db = SessionLocalInternal()
    try:
        yield db
    finally:
        db.close()
