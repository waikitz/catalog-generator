import os
import uuid
import logging
from typing import List, Optional

from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import GeneratedImage, AppSetting, Prompt
from app.services.ai_service import generate_catalog_image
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
    product_ids: str = Form(...),
    custom_prompt: Optional[str] = Form(None),
    prompt_id: Optional[int] = Form(None),
    db: Session = Depends(get_db),
):
    """
    Generate catalog images manually.
    product_ids: comma-separated list matching the order of uploaded images.
    """
    api_key = _get_setting(db, "gemini_api_key") or settings.GEMINI_API_KEY
    model_name = _get_setting(db, "gemini_model") or settings.GEMINI_MODEL

    # Parse product IDs
    pid_list = [p.strip() for p in product_ids.split(",") if p.strip()]

    if len(pid_list) != len(images):
        raise HTTPException(
            status_code=400,
            detail=f"Number of product IDs ({len(pid_list)}) must match number of images ({len(images)})",
        )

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

    # Save uploaded images
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
    os.makedirs(settings.GENERATED_DIR, exist_ok=True)

    results = []
    for image, product_id in zip(images, pid_list):
        suffix = os.path.splitext(image.filename or "")[1] or ".jpg"
        saved_filename = f"{uuid.uuid4().hex}{suffix}"
        saved_path = os.path.join(settings.UPLOAD_DIR, saved_filename)

        content = await image.read()
        with open(saved_path, "wb") as f:
            f.write(content)

        # Create DB record
        db_img = GeneratedImage(
            product_id=product_id,
            source_image_path=saved_path,
            source_image_filename=image.filename,
            prompt_used=prompt_text,
            status="processing",
        )
        db.add(db_img)
        db.commit()
        db.refresh(db_img)

        results.append({
            "id": db_img.id,
            "product_id": product_id,
            "source_path": saved_path,
            "source_filename": image.filename,
            "prompt": prompt_text,
        })

    # Process in background
    background_tasks.add_task(
        _process_manual_items,
        results,
        api_key,
        model_name,
    )

    return {
        "message": f"Processing {len(results)} image(s)",
        "job_ids": [r["id"] for r in results],
        "items": results,
    }


def _process_manual_items(items: list, api_key: str, model_name: str):
    """Background task to process manual generation items."""
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        for item in items:
            db_img = db.query(GeneratedImage).filter(GeneratedImage.id == item["id"]).first()
            if not db_img:
                continue
            try:
                result = generate_catalog_image(
                    source_image_path=item["source_path"],
                    prompt=item["prompt"],
                    product_id=item["product_id"],
                    output_dir=settings.GENERATED_DIR,
                    api_key=api_key,
                    model_name=model_name,
                )
                db_img.generated_image_path = result["path"]
                db_img.generated_image_filename = result["filename"]
                db_img.status = "completed"
            except Exception as e:
                logger.error(f"Failed to generate image for {item['product_id']}: {e}")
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
