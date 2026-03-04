import os
import io
import zipfile
from typing import List, Optional
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from sqlalchemy.orm import Session
from sqlalchemy import desc
from pydantic import BaseModel

from app.database import get_db
from app.models import GeneratedImage

router = APIRouter(prefix="/api/history", tags=["history"])


class ImageResponse(BaseModel):
    id: int
    product_id: str
    source_image_filename: Optional[str]
    generated_image_filename: Optional[str]
    prompt_used: Optional[str]
    status: str
    error_message: Optional[str]
    batch_job_id: Optional[int]
    created_at: datetime

    class Config:
        from_attributes = True


class BulkDeleteRequest(BaseModel):
    ids: List[int]


class BulkDownloadRequest(BaseModel):
    ids: List[int]


@router.get("", response_model=dict)
def get_history(
    page: int = Query(1, ge=1),
    per_page: int = Query(24, ge=1, le=100),
    product_id: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    query = db.query(GeneratedImage).order_by(desc(GeneratedImage.created_at))

    if product_id:
        query = query.filter(GeneratedImage.product_id.ilike(f"%{product_id}%"))
    if status:
        query = query.filter(GeneratedImage.status == status)

    total = query.count()
    items = query.offset((page - 1) * per_page).limit(per_page).all()

    return {
        "total": total,
        "page": page,
        "per_page": per_page,
        "pages": (total + per_page - 1) // per_page,
        "items": [
            {
                "id": img.id,
                "product_id": img.product_id,
                "source_image_filename": img.source_image_filename,
                "generated_image_filename": img.generated_image_filename,
                "prompt_used": img.prompt_used,
                "status": img.status,
                "error_message": img.error_message,
                "batch_job_id": img.batch_job_id,
                "created_at": img.created_at.isoformat() if img.created_at else None,
                "thumbnail_url": f"/generated/{img.generated_image_filename}"
                if img.generated_image_filename
                else None,
            }
            for img in items
        ],
    }


@router.delete("/{image_id}")
def delete_image(image_id: int, db: Session = Depends(get_db)):
    img = db.query(GeneratedImage).filter(GeneratedImage.id == image_id).first()
    if not img:
        raise HTTPException(status_code=404, detail="Image not found")

    # Delete file from disk
    if img.generated_image_path and os.path.exists(img.generated_image_path):
        os.remove(img.generated_image_path)

    db.delete(img)
    db.commit()
    return {"message": "Image deleted"}


@router.post("/delete-bulk")
def delete_bulk(req: BulkDeleteRequest, db: Session = Depends(get_db)):
    deleted = 0
    for image_id in req.ids:
        img = db.query(GeneratedImage).filter(GeneratedImage.id == image_id).first()
        if img:
            if img.generated_image_path and os.path.exists(img.generated_image_path):
                os.remove(img.generated_image_path)
            db.delete(img)
            deleted += 1
    db.commit()
    return {"message": f"Deleted {deleted} images"}


@router.get("/{image_id}/download")
def download_image(image_id: int, db: Session = Depends(get_db)):
    img = db.query(GeneratedImage).filter(GeneratedImage.id == image_id).first()
    if not img:
        raise HTTPException(status_code=404, detail="Image not found")
    if not img.generated_image_path or not os.path.exists(img.generated_image_path):
        raise HTTPException(status_code=404, detail="Image file not found on disk")

    return FileResponse(
        img.generated_image_path,
        filename=img.generated_image_filename or f"catalog_{image_id}.jpg",
        media_type="application/octet-stream",
    )


@router.post("/download-zip")
def download_zip(req: BulkDownloadRequest, db: Session = Depends(get_db)):
    images = (
        db.query(GeneratedImage)
        .filter(GeneratedImage.id.in_(req.ids))
        .all()
    )

    if not images:
        raise HTTPException(status_code=404, detail="No images found")

    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        for img in images:
            if img.generated_image_path and os.path.exists(img.generated_image_path):
                filename = img.generated_image_filename or f"catalog_{img.id}.jpg"
                zf.write(img.generated_image_path, filename)

    zip_buffer.seek(0)

    return StreamingResponse(
        zip_buffer,
        media_type="application/zip",
        headers={"Content-Disposition": "attachment; filename=catalog_images.zip"},
    )
