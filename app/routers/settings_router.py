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


@router.get("/list-models")
def list_models(db: Session = Depends(get_db)):
    """List all available Gemini models for this API key."""
    import traceback
    api_key = _get_setting(db, "gemini_api_key") or app_settings.GEMINI_API_KEY
    if not api_key:
        raise HTTPException(status_code=400, detail="API key not configured. Save your API key first.")
    try:
        from google import genai
        client = genai.Client(api_key=api_key)
        # Consume the pager into a list
        all_models = list(client.models.list())
        result = []
        for m in all_models:
            name = getattr(m, "name", "") or ""
            if not name:
                continue
            display = getattr(m, "display_name", "") or name
            supported = getattr(m, "supported_actions", None) or []
            result.append({
                "name": name,
                "display_name": display,
                "supported_actions": list(supported),
            })
        # Sort: generateContent-capable first, then alphabetical
        result.sort(key=lambda x: (
            0 if any("generate" in str(a).lower() for a in x["supported_actions"]) else 1,
            x["name"]
        ))
        logger.info(f"Listed {len(result)} models")
        return {"models": result, "count": len(result)}
    except Exception as e:
        logger.error(f"list_models error: {traceback.format_exc()}")
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/test-api")
def test_api(db: Session = Depends(get_db)):
    """Test Gemini API connectivity."""
    api_key = _get_setting(db, "gemini_api_key") or app_settings.GEMINI_API_KEY
    model = _get_setting(db, "gemini_model") or app_settings.GEMINI_MODEL

    if not api_key:
        raise HTTPException(status_code=400, detail="API key not configured")

    try:
        from google import genai
        client = genai.Client(api_key=api_key)

        # First verify key works by listing models
        models_resp = client.models.list()
        model_names = [getattr(m, "name", "") for m in models_resp]

        # Try generate with the configured model
        response = client.models.generate_content(
            model=model,
            contents="Reply with exactly: API connection successful",
        )
        text = response.text if hasattr(response, "text") else str(response)
        return {"success": True, "model": model, "response": text[:200]}
    except Exception as e:
        err = str(e)
        # Give a helpful hint if it's a model-not-found error
        if "not found" in err.lower() or "404" in err:
            raise HTTPException(
                status_code=400,
                detail=f"Model '{model}' not found. Use 'List Available Models' to see valid names.",
            )
        raise HTTPException(status_code=400, detail=f"API test failed: {err}")


def tunnel_start_internal() -> str:
    """Start ngrok tunnel and return public URL. Raises on failure."""
    global _ngrok_tunnel
    if _ngrok_tunnel:
        return _ngrok_tunnel.public_url
    from pyngrok import ngrok
    _ngrok_tunnel = ngrok.connect(8000, "http")
    logger.info(f"ngrok tunnel started: {_ngrok_tunnel.public_url}")
    return _ngrok_tunnel.public_url


def tunnel_stop_internal():
    """Stop ngrok tunnel if active."""
    global _ngrok_tunnel
    if not _ngrok_tunnel:
        return
    try:
        from pyngrok import ngrok
        ngrok.disconnect(_ngrok_tunnel.public_url)
    except Exception as e:
        logger.warning(f"Error disconnecting tunnel: {e}")
    finally:
        _ngrok_tunnel = None
    logger.info("ngrok tunnel stopped")


@router.post("/tunnel/start")
def start_tunnel():
    try:
        url = tunnel_start_internal()
        return {"url": url, "message": "Tunnel started"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to start tunnel: {str(e)}")


@router.post("/tunnel/stop")
def stop_tunnel():
    if not _ngrok_tunnel:
        return {"message": "No active tunnel"}
    try:
        tunnel_stop_internal()
        return {"message": "Tunnel stopped"}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to stop tunnel: {str(e)}")


@router.get("/tunnel/status")
def tunnel_status():
    return {
        "active": _ngrok_tunnel is not None,
        "url": _ngrok_tunnel.public_url if _ngrok_tunnel else None,
    }
