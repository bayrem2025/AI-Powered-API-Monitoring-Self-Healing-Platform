"""
REST API Router for Internal Platform Settings.
"""

from datetime import datetime, timezone
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from internal_app.db import get_internal_db, PlatformSettingsModel
from internal_app.schemas import SettingSchema, SettingUpdatePayload

router = APIRouter(prefix="/settings", tags=["Internal - Settings"])


@router.get("", response_model=List[SettingSchema])
async def list_settings(db: Session = Depends(get_internal_db)):
    """Retrieves all configurable platform settings."""
    return db.query(PlatformSettingsModel).all()


@router.get("/{key}", response_model=SettingSchema)
async def get_setting(key: str, db: Session = Depends(get_internal_db)):
    """Retrieves a specific setting by key."""
    setting = db.query(PlatformSettingsModel).filter(PlatformSettingsModel.key == key).first()
    if not setting:
        raise HTTPException(status_code=404, detail=f"Setting key '{key}' not found")
    return setting


@router.put("/{key}", response_model=SettingSchema)
async def update_setting(
    key: str,
    payload: SettingUpdatePayload,
    db: Session = Depends(get_internal_db),
):
    """Updates a platform setting value."""
    setting = db.query(PlatformSettingsModel).filter(PlatformSettingsModel.key == key).first()
    if not setting:
        raise HTTPException(status_code=404, detail=f"Setting key '{key}' not found")

    setting.value = payload.value
    setting.updated_at = datetime.now(tz=timezone.utc)
    db.commit()
    db.refresh(setting)
    return setting
