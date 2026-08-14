"""
Configuration settings for the internal application.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
DATABASE_URL = os.getenv("INTERNAL_DATABASE_URL", f"sqlite:///{BASE_DIR}/internal_app.db")

APP_TITLE = "Platform Internal Management Console"
APP_DESCRIPTION = "APIs REST, GraphQL et Interface de Contrôle et Self-Healing"
APP_VERSION = "1.0.0"

DEFAULT_ALERT_THRESHOLD_MS = float(os.getenv("DEFAULT_ALERT_THRESHOLD_MS", "500.0"))
DEFAULT_HEALING_STRATEGY = os.getenv("DEFAULT_HEALING_STRATEGY", "auto_retry_backoff")
