from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.triage import router as triage_router

__all__ = ["health_router", "triage_router"]
