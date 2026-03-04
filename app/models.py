from sqlalchemy import Column, Integer, String, Text, Boolean, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.database import Base


class Prompt(Base):
    __tablename__ = "prompts"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    is_default = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())


class GeneratedImage(Base):
    __tablename__ = "generated_images"

    id = Column(Integer, primary_key=True, index=True)
    product_id = Column(String(255), nullable=False, index=True)
    source_image_path = Column(String(512))
    source_image_filename = Column(String(255))
    generated_image_path = Column(String(512))
    generated_image_filename = Column(String(255))
    prompt_used = Column(Text)
    status = Column(String(50), default="completed")
    error_message = Column(Text)
    batch_job_id = Column(Integer, ForeignKey("batch_jobs.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    batch_job = relationship("BatchJob", back_populates="generated_images")


class BatchJob(Base):
    __tablename__ = "batch_jobs"

    id = Column(Integer, primary_key=True, index=True)
    spreadsheet_filename = Column(String(255))
    status = Column(String(50), default="pending")
    total_items = Column(Integer, default=0)
    processed_items = Column(Integer, default=0)
    failed_items = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True), nullable=True)

    generated_images = relationship("GeneratedImage", back_populates="batch_job")
    items = relationship("BatchItem", back_populates="job")


class BatchItem(Base):
    __tablename__ = "batch_items"

    id = Column(Integer, primary_key=True, index=True)
    job_id = Column(Integer, ForeignKey("batch_jobs.id"))
    product_id = Column(String(255))
    source_image_path = Column(String(512))
    prompt = Column(Text)
    status = Column(String(50), default="pending")
    generated_image_id = Column(Integer, ForeignKey("generated_images.id"), nullable=True)
    error_message = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    job = relationship("BatchJob", back_populates="items")


class AppSetting(Base):
    __tablename__ = "app_settings"

    key = Column(String(255), primary_key=True)
    value = Column(Text)
