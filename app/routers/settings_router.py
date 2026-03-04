import logging
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.database import get_db
from app.models import AppSetting
from app.config import settings as app_settings

router = APIRouter(prefix="/api/settings", tags=["settings"])
logger = logging.getLogger(__name__)

_ngrok_tunnel = None


class SettingsUpdate(BaseModel):
    gemini_api_key: Optional[str] = None
    gemini_model: Optional[str] = None


def _set_setting(db: Session, key: str, value: str):
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    if row:
        row.value = value
    else:
        db.add(AppSetting(key=key, value=value))
    db.commit()


def _get_setting(db: Session, key: str, default: str = "") -> str:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    return row.value if row else default


@router.get("")
def get_settings(db: Session = Depends(get_db)):
    api_key = _get_setting(db, "gemini_api_key") or app_settings.GEMINI_API_KEY
    model = _get_setting(db, "gemini_model") or app_settings.GEMINI_MODEL
    return {
        "gemini_api_key": "***" + api_key[-4:] if len(api_key) > 4 else ("set" if api_key else ""),
        "gemini_api_key_set": bool(api_key),
        "gemini_model": model,
        "tunnel_active": _ngrok_tunnel is not None,
        "tunnel_url": _ngrok_tunnel.public_url if _ngrok_tunnel else None,
    }


@router.put("")
def update_settings(data: SettingsUpdate, db: Session = Depends(get_db)):
    if data.gemini_api_key is not None:
        _set_setting(db, "gemini_api_key", data.gemini_api_key)
    if data.gemini_model is not None:
        _set_setting(db, "gemini_model", data.gemini_model)
    return {"message": "Settings updated"}


@router.post("/test-api")
def test_api(db: Session = Depends(get_db)):
    """Test Gemini API connectivity."""
    api_key = _get_setting(db, "gemini_api_key") or app_settings.GEMINI_API_KEY
    model = _get_setting(db, "gemini_model") or app_settings.GEMINI_MODEL

    if not api_key:
        raise HTTPException(status_code=400, detail="API key not configured")

    try:
        from google import genai
        from google.genai import types

        client = genai.Client(api_key=api_key)
        response = client.models.generate_content(
            model=model,
            contents="Say 'API connection successful' in exactly those words.",
        )
        text = response.text if hasattr(response, "text") else str(response)
        return {"success": True, "model": model, "response": text[:200]}
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"API test failed: {str(e)}")


@router.post("/tunnel/start")
def start_tunnel():
    global _ngrok_tunnel
    if _ngrok_tunnel:
        return {"url": _ngrok_tunnel.public_url, "message": "Tunnel already active"}
    try:
        from pyngrok import ngrok

        _ngrok_tunnel = ngrok.connect(8000, "http")
        logger.info(f"ngrok tunnel started: {_ngrok_tunnel.public_url}")
        return {"url": _ngrok_tunnel.public_url, "message": "Tunnel started"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start tunnel: {str(e)}")


@router.post("/tunnel/stop")
def stop_tunnel():
    global _ngrok_tunnel
    if not _ngrok_tunnel:
        return {"message": "No active tunnel"}
    try:
        from pyngrok import ngrok

        ngrok.disconnect(_ngrok_tunnel.public_url)
        _ngrok_tunnel = None
        return {"message": "Tunnel stopped"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to stop tunnel: {str(e)}")


@router.get("/tunnel/status")
def tunnel_status():
    return {
        "active": _ngrok_tunnel is not None,
        "url": _ngrok_tunnel.public_url if _ngrok_tunnel else None,
    }
