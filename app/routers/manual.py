import os
import uuid
import logging
from typing import List, Optional

from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import GeneratedImage, AppSetting, Prompt
from app.services.ai_service import generate_catalog_image_multi
from app.config import settings

router = APIRouter(prefix="/api/manual", tags=["manual"])
logger = logging.getLogger(__name__)


def _get_setting(db: Session, key: str, default: str = "") -> str:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    return row.value if row else default


def _get_default_prompt(db: Session) -> Optional[str]:
    prompt = db.query(Prompt).filter(Prompt.is_default == True).first()
    return prompt.content if prompt else None


@router.post("/generate")
async def generate_manual(
    background_tasks: BackgroundTasks,
    images: List[UploadFile] = File(...),
    product_id: str = Form(...),
    custom_prompt: Optional[str] = Form(None),
    prompt_id: Optional[int] = Form(None),
    db: Session = Depends(get_db),
):
    """
    Generate one catalog image from one or more source images sent in a single API call.
    All uploaded images are passed together to the AI model simultaneously.
    """
    api_key = _get_setting(db, "gemini_api_key") or settings.GEMINI_API_KEY
    model_name = _get_setting(db, "gemini_model") or settings.GEMINI_MODEL

    # Determine prompt
    prompt_text = None
    if custom_prompt and custom_prompt.strip():
        prompt_text = custom_prompt.strip()
    elif prompt_id:
        p = db.query(Prompt).filter(Prompt.id == prompt_id).first()
        if p:
            prompt_text = p.content
    if not prompt_text:
        prompt_text = _get_default_prompt(db)
    if not prompt_text:
        raise HTTPException(
            status_code=400,
            detail="No prompt available. Please add a default prompt in Prompt Manager.",
        )

    # Save all uploaded images to disk
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    os.makedirs(settings.GENERATED_DIR, exist_ok=True)

    saved_paths = []
    first_filename = None
    for image in images:
        suffix = os.path.splitext(image.filename or "")[1] or ".jpg"
        saved_filename = f"{uuid.uuid4().hex}{suffix}"
        saved_path = os.path.join(settings.UPLOAD_DIR, saved_filename)
        content = await image.read()
        with open(saved_path, "wb") as f:
            f.write(content)
        saved_paths.append(saved_path)
        if first_filename is None:
            first_filename = image.filename

    # One DB record for the whole submission
    db_img = GeneratedImage(
        product_id=product_id,
        source_image_path=saved_paths[0],
        source_image_filename=first_filename,
        prompt_used=prompt_text,
        status="processing",
    )
    db.add(db_img)
    db.commit()
    db.refresh(db_img)

    background_tasks.add_task(
        _process_manual_item,
        db_img.id,
        saved_paths,
        product_id,
        prompt_text,
        api_key,
        model_name,
    )

    return {
        "message": f"Processing {len(saved_paths)} image(s) in a single API call",
        "job_ids": [db_img.id],
        "items": [{"id": db_img.id, "product_id": product_id}],
    }


def _process_manual_item(
    image_id: int,
    source_paths: list,
    product_id: str,
    prompt_text: str,
    api_key: str,
    model_name: str,
):
    """Background task: send all source images to Gemini in one call."""
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        db_img = db.query(GeneratedImage).filter(GeneratedImage.id == image_id).first()
        if not db_img:
            return
        try:
            result = generate_catalog_image_multi(
                source_image_paths=source_paths,
                prompt=prompt_text,
                product_id=product_id,
                output_dir=settings.GENERATED_DIR,
                api_key=api_key,
                model_name=model_name,
            )
            db_img.generated_image_path = result["path"]
            db_img.generated_image_filename = result["filename"]
            db_img.status = "completed"
        except Exception as e:
            logger.error(f"Failed to generate image for {product_id}: {e}")
            db_img.status = "failed"
            db_img.error_message = str(e)
        db.commit()
    finally:
        db.close()


@router.get("/status/{image_id}")
def get_generation_status(image_id: int, db: Session = Depends(get_db)):
    img = db.query(GeneratedImage).filter(GeneratedImage.id == image_id).first()
    if not img:
        raise HTTPException(status_code=404, detail="Image not found")
    return {
        "id": img.id,
        "product_id": img.product_id,
        "status": img.status,
        "error_message": img.error_message,
        "generated_image_filename": img.generated_image_filename,
        "thumbnail_url": f"/generated/{img.generated_image_filename}"
        if img.generated_image_filename
        else None,
    }
