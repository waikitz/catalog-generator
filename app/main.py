import os
import logging
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.database import engine
from app.models import Base, Prompt, AppSetting
from app.database import SessionLocal
from app.routers import batch, manual, prompts, history, settings_router
from app.routers.settings_router import tunnel_start_internal, tunnel_stop_internal

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create DB tables
Base.metadata.create_all(bind=engine)

# Ensure directories exist
for d in ("uploads", "generated", "data"):
    os.makedirs(d, exist_ok=True)

app = FastAPI(title="Catalog Generator", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def no_cache_js_css(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith(("/js/", "/css/")):
        response.headers["Cache-Control"] = "no-store"
    return response

# API routers
app.include_router(batch.router)
app.include_router(manual.router)
app.include_router(prompts.router)
app.include_router(history.router)
app.include_router(settings_router.router)

# Serve generated & uploaded files
app.mount("/generated", StaticFiles(directory="generated"), name="generated")
app.mount("/uploads", StaticFiles(directory="uploads"), name="uploads")

# Serve frontend assets
app.mount("/css", StaticFiles(directory="static/css"), name="css")
app.mount("/js", StaticFiles(directory="static/js"), name="js")


@app.get("/")
async def root():
    return FileResponse("static/index.html")


@app.exception_handler(404)
async def not_found(request: Request, exc):
    # Serve index.html for frontend routes (SPA fallback)
    if not request.url.path.startswith("/api/") and not request.url.path.startswith(
        ("/generated/", "/uploads/", "/css/", "/js/")
    ):
        return FileResponse("static/index.html")
    return JSONResponse(status_code=404, content={"detail": "Not found"})


def seed_default_prompt():
    """Create a default prompt if none exist."""
    db = SessionLocal()
    try:
        count = db.query(Prompt).count()
        if count == 0:
            default = Prompt(
                name="Professional Catalog",
                content=(
                    "Transform this product image into a high-quality professional e-commerce catalog photo. "
                    "Use a clean white background with soft, even studio lighting. "
                    "The product should be centered and well-lit, showing fine details clearly. "
                    "Make it look premium and suitable for a luxury brand catalog. "
                    "Product ID: {Prod_id}"
                ),
                is_default=True,
            )
            db.add(default)
            db.commit()
            logger.info("Created default prompt")
    finally:
        db.close()


@app.on_event("startup")
async def startup_event():
    seed_default_prompt()
    try:
        url = tunnel_start_internal()
        logger.info(f"Tunnel auto-started: {url}")
    except Exception as e:
        logger.warning(f"Could not auto-start tunnel: {e}")
    logger.info("Catalog Generator started successfully")


@app.on_event("shutdown")
async def shutdown_event():
    try:
        tunnel_stop_internal()
    except Exception as e:
        logger.warning(f"Could not stop tunnel on shutdown: {e}")
