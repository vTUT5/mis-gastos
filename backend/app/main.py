"""API FastAPI de control de gastos personales: composición de la app."""
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .db import init_db
from .routers import budgets, insights, transactions, uploads
from .routers.uploads import MAX_UPLOAD_BYTES, UPLOAD_PATH

# Margen sobre el límite para el overhead del multipart (boundaries, cabeceras).
CONTENT_LENGTH_MARGIN = 1024 * 1024


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="Control de gastos", lifespan=lifespan)
app.include_router(uploads.router)
app.include_router(transactions.router)
app.include_router(budgets.router)
app.include_router(insights.router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["Content-Type", "X-Requested-With"],
)


@app.middleware("http")
async def reject_oversized_upload(request: Request, call_next):
    """Rechaza temprano (por Content-Length) uploads claramente sobre el límite.

    Limitación: Content-Length lo declara el cliente y puede faltar (chunked);
    por eso el endpoint vuelve a validar el tamaño real tras recibir el multipart.
    """
    if request.method == "POST" and request.url.path == UPLOAD_PATH:
        declared = request.headers.get("content-length", "")
        if declared.isdigit() and int(declared) > MAX_UPLOAD_BYTES + CONTENT_LENGTH_MARGIN:
            return JSONResponse(
                status_code=413, content={"detail": "El archivo supera el límite de 5 MB."}
            )
    return await call_next(request)
