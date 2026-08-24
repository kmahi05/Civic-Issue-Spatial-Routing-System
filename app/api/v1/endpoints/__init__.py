from app.api.v1.endpoints.health import router as health_router
from app.api.v1.endpoints.triage import router as triage_router
from app.api.v1.endpoints.spatial import router as spatial_router
from app.api.v1.endpoints.optimizer import router as optimizer_router
from app.api.v1.endpoints.assignment import router as assignment_router
from app.api.v1.endpoints.issues import router as issues_router

__all__ = [
    "health_router",
    "triage_router",
    "spatial_router",
    "optimizer_router",
    "assignment_router",
    "issues_router",
]
