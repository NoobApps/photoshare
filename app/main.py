from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from app.db.session import Base, engine
from app.api.routes import auth, users, photos, comments, ratings

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="PhotoShare REST API",
    description="REST API застосунок для обміну світлинами, трансформацій через Cloudinary, QR-кодів, коментарів та оцінок.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(users.router)
app.include_router(photos.router)
app.include_router(comments.router)
app.include_router(ratings.router)


@app.get("/api/health", tags=["Health"])
def health_check():
    return {"status": "ok", "service": "PhotoShare API"}


DIST_DIR = Path(__file__).resolve().parent.parent / "frontend" / "dist"

if (DIST_DIR / "assets").exists():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")


@app.get("/", include_in_schema=False)
def serve_vue_index():
    index_file = DIST_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)
    return JSONResponse(
        {
            "message": "Vue frontend is not built yet. Run 'npm install && npm run build' inside frontend/ or run 'npm run dev' on http://localhost:5173",
            "docs": "/docs",
        }
    )


@app.get("/{full_path:path}", include_in_schema=False)
def serve_vue_spa(full_path: str):
    if full_path.startswith(("api/", "docs", "redoc", "openapi.json")):
        raise HTTPException(status_code=404, detail="Not found")
    candidate = DIST_DIR / full_path
    if candidate.is_file():
        return FileResponse(candidate)
    index_file = DIST_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)
    raise HTTPException(status_code=404, detail="Frontend build not found")
