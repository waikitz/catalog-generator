import os
import uuid
import zipfile
import logging
from typing import Optional, List

from fastapi import APIRouter, UploadFile, File, Form, Depends, HTTPException, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models import BatchJob, BatchItem, GeneratedImage, AppSetting, Prompt
from app.services.spreadsheet_service import parse_spreadsheet, get_column_summary
from app.services.ai_service import generate_catalog_image
from app.config import settings

router = APIRouter(prefix="/api/batch", tags=["batch"])
logger = logging.getLogger(__name__)


def _get_setting(db: Session, key: str, default: str = "") -> str:
    row = db.query(AppSetting).filter(AppSetting.key == key).first()
    return row.value if row else default


@router.post("/preview")
async def preview_spreadsheet(
    spreadsheet: UploadFile = File(...),
):
    """Parse and preview the spreadsheet without starting a job."""
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    suffix = os.path.splitext(spreadsheet.filename or "")[1] or ".xlsx"
    tmp_path = os.path.join(settings.UPLOAD_DIR, f"preview_{uuid.uuid4().hex}{suffix}")

    content = await spreadsheet.read()
    with open(tmp_path, "wb") as f:
        f.write(content)

    try:
        summary = get_column_summary(tmp_path)
        return {
            "filename": spreadsheet.filename,
            "tmp_path": tmp_path,
            **summary,
        }
    except Exception as e:
        os.remove(tmp_path)
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/process")
async def start_batch(
    background_tasks: BackgroundTasks,
    spreadsheet_path: str = Form(...),
    images: Optional[List[UploadFile]] = File(None),
    images_zip: Optional[UploadFile] = File(None),
    prompt_id: Optional[int] = Form(None),
    db: Session = Depends(get_db),
):
    """
    Start a batch processing job.
    - spreadsheet_path: path returned by /preview
    - images: optional individual image uploads
    - images_zip: optional zip file containing images
    - prompt_id: default prompt to use when row has no custom prompt
    """
    api_key = _get_setting(db, "gemini_api_key") or settings.GEMINI_API_KEY
    model_name = _get_setting(db, "gemini_model") or settings.GEMINI_MODEL

    if not os.path.exists(spreadsheet_path):
        raise HTTPException(status_code=400, detail="Spreadsheet file not found. Please re-upload.")

    # Parse spreadsheet — pass upload dir so embedded Excel images are extracted
    try:
        items = parse_spreadsheet(spreadsheet_path, extract_dir=settings.UPLOAD_DIR)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Spreadsheet parse error: {e}")

    if not items:
        raise HTTPException(status_code=400, detail="No valid rows found in spreadsheet")

    # Determine default prompt
    default_prompt = None
    if prompt_id:
        p = db.query(Prompt).filter(Prompt.id == prompt_id).first()
        if p:
            default_prompt = p.content
    if not default_prompt:
        p = db.query(Prompt).filter(Prompt.is_default == True).first()
        if p:
            default_prompt = p.content

    # Build image lookup map (filename -> path on disk)
    image_map: dict[str, str] = {}
    os.makedirs(settings.UPLOAD_DIR, exist_ok=True)

    # Handle individual image uploads
    if images:
        for img_file in images:
            if img_file and img_file.filename:
                suffix = os.path.splitext(img_file.filename)[1] or ".jpg"
                saved_name = f"{uuid.uuid4().hex}{suffix}"
                saved_path = os.path.join(settings.UPLOAD_DIR, saved_name)
                content = await img_file.read()
                with open(saved_path, "wb") as f:
                    f.write(content)
                image_map[img_file.filename] = saved_path
                image_map[os.path.splitext(img_file.filename)[0]] = saved_path

    # Handle zip upload
    if images_zip and images_zip.filename:
        zip_content = await images_zip.read()
        zip_dir = os.path.join(settings.UPLOAD_DIR, f"zip_{uuid.uuid4().hex}")
        os.makedirs(zip_dir, exist_ok=True)
        import io as _io
        with zipfile.ZipFile(_io.BytesIO(zip_content)) as zf:
            zf.extractall(zip_dir)
        for root, _, files in os.walk(zip_dir):
            for fname in files:
                full_path = os.path.join(root, fname)
                image_map[fname] = full_path
                image_map[os.path.splitext(fname)[0]] = full_path

    # Create batch job
    job = BatchJob(
        spreadsheet_filename=os.path.basename(spreadsheet_path),
        status="processing",
        total_items=len(items),
        processed_items=0,
        failed_items=0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    # Create batch items
    batch_items = []
    for item in items:
        # Resolve image path
        image_path = None
        if item["image_file"]:
            file_val = item["image_file"]
            # 1. Already an existing file on disk (e.g. embedded image extracted from Excel)
            if os.path.exists(file_val):
                image_path = file_val
            # 2. Lookup in manually-uploaded image map (by filename)
            elif file_val in image_map:
                image_path = image_map[file_val]
            else:
                base = os.path.splitext(file_val)[0]
                if base in image_map:
                    image_path = image_map[base]
            # 3. URL — will be downloaded during background processing
            if not image_path and file_val.startswith(("http://", "https://")):
                image_path = file_val

        bi = BatchItem(
            job_id=job.id,
            product_id=item["product_id"],
            source_image_path=image_path,
            prompt=item["prompt"] or default_prompt,
            status="pending",
        )
        db.add(bi)
        batch_items.append(bi)

    db.commit()

    # Start background processing
    background_tasks.add_task(
        _process_batch_job,
        job.id,
        api_key,
        model_name,
        default_prompt,
    )

    return {
        "job_id": job.id,
        "total_items": len(items),
        "message": f"Batch job started with {len(items)} items",
    }


@router.get("/{job_id}/status")
def get_batch_status(job_id: int, db: Session = Depends(get_db)):
    job = db.query(BatchJob).filter(BatchJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")

    items = db.query(BatchItem).filter(BatchItem.job_id == job_id).all()
    item_details = []
    for item in items:
        detail = {
            "id": item.id,
            "product_id": item.product_id,
            "status": item.status,
            "error_message": item.error_message,
            "generated_image_id": None,
            "generated_image_filename": None,
            "thumbnail_url": None,
        }
        if item.generated_image_id:
            gi = db.query(GeneratedImage).filter(GeneratedImage.id == item.generated_image_id).first()
            if gi:
                detail["generated_image_id"] = gi.id
                detail["generated_image_filename"] = gi.generated_image_filename
                detail["thumbnail_url"] = (
                    f"/generated/{gi.generated_image_filename}" if gi.generated_image_filename else None
                )
        item_details.append(detail)

    return {
        "job_id": job.id,
        "status": job.status,
        "total_items": job.total_items,
        "processed_items": job.processed_items,
        "failed_items": job.failed_items,
        "progress_pct": round(job.processed_items / max(job.total_items, 1) * 100, 1),
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "items": item_details,
    }


@router.get("")
def list_jobs(db: Session = Depends(get_db)):
    jobs = db.query(BatchJob).order_by(BatchJob.created_at.desc()).limit(20).all()
    return [
        {
            "id": j.id,
            "spreadsheet_filename": j.spreadsheet_filename,
            "status": j.status,
            "total_items": j.total_items,
            "processed_items": j.processed_items,
            "failed_items": j.failed_items,
            "created_at": j.created_at.isoformat() if j.created_at else None,
        }
        for j in jobs
    ]


def _process_batch_job(job_id: int, api_key: str, model_name: str, default_prompt: Optional[str]):
    """Background task to process all items in a batch job."""
    from app.database import SessionLocal
    from datetime import datetime, timezone

    db = SessionLocal()
    try:
        job = db.query(BatchJob).filter(BatchJob.id == job_id).first()
        if not job:
            return

        items = db.query(BatchItem).filter(BatchItem.job_id == job_id).all()
        os.makedirs(settings.GENERATED_DIR, exist_ok=True)

        for item in items:
            item.status = "processing"
            db.commit()

            prompt = item.prompt or default_prompt
            if not prompt:
                item.status = "failed"
                item.error_message = "No prompt available for this item"
                job.failed_items += 1
                db.commit()
                continue

            source_path = item.source_image_path
            if not source_path:
                item.status = "failed"
                item.error_message = "No source image provided"
                job.failed_items += 1
                db.commit()
                continue

            # Download if URL
            if source_path.startswith(("http://", "https://")):
                try:
                    import httpx
                    resp = httpx.get(source_path, timeout=30)
                    resp.raise_for_status()
                    ext = ".jpg"
                    content_type = resp.headers.get("content-type", "")
                    if "png" in content_type:
                        ext = ".png"
                    elif "webp" in content_type:
                        ext = ".webp"
                    tmp_path = os.path.join(settings.UPLOAD_DIR, f"dl_{uuid.uuid4().hex}{ext}")
                    with open(tmp_path, "wb") as f:
                        f.write(resp.content)
                    source_path = tmp_path
                except Exception as e:
                    item.status = "failed"
                    item.error_message = f"Failed to download image: {e}"
                    job.failed_items += 1
                    db.commit()
                    continue

            try:
                result = generate_catalog_image(
                    source_image_path=source_path,
                    prompt=prompt,
                    product_id=item.product_id,
                    output_dir=settings.GENERATED_DIR,
                    api_key=api_key,
                    model_name=model_name,
                )
                # Create GeneratedImage record
                gi = GeneratedImage(
                    product_id=item.product_id,
                    source_image_path=source_path,
                    source_image_filename=os.path.basename(source_path),
                    generated_image_path=result["path"],
                    generated_image_filename=result["filename"],
                    prompt_used=prompt,
                    status="completed",
                    batch_job_id=job_id,
                )
                db.add(gi)
                db.commit()
                db.refresh(gi)

                item.generated_image_id = gi.id
                item.status = "completed"
                job.processed_items += 1

            except Exception as e:
                logger.error(f"Failed to process item {item.id}: {e}")
                item.status = "failed"
                item.error_message = str(e)
                job.failed_items += 1

            db.commit()

        # Finalize job
        job.status = "completed" if job.failed_items == 0 else "completed_with_errors"
        job.completed_at = datetime.now(timezone.utc)
        db.commit()

    except Exception as e:
        logger.error(f"Batch job {job_id} failed: {e}")
        job = db.query(BatchJob).filter(BatchJob.id == job_id).first()
        if job:
            job.status = "failed"
            db.commit()
    finally:
        db.close()
