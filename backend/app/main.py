"""FastAPI application entry point."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.accuracy import router as accuracy_router
from app.api.anomalies import router as anomalies_router
from app.api.ask import router as ask_router
from app.api.histogram import router as histogram_router
from app.api.logs import router as logs_router
from app.api.summaries import router as summaries_router
from app.api.upload import router as upload_router

app = FastAPI(title="LogWhisperer")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(accuracy_router)
app.include_router(anomalies_router)
app.include_router(ask_router)
app.include_router(histogram_router)
app.include_router(logs_router)
app.include_router(summaries_router)
app.include_router(upload_router)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report whether the API is running."""
    return {"status": "ok"}
