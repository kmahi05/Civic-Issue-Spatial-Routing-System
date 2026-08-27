from fastapi import APIRouter
from app.api.v1.endpoints import (
    health_router,
    issues_router,
    workers_router,
    analytics_router,
    triage_router,
    spatial_router,
    optimizer_router,
    assignment_router,
)

api_router = APIRouter()

# Register sub-routers
api_router.include_router(health_router, tags=["System Health"])
api_router.include_router(issues_router, prefix="/issues", tags=["Citizen Reporting & Incident Lifecycle"])
api_router.include_router(workers_router, prefix="/workers", tags=["Municipal Field Personnel Management"])
api_router.include_router(analytics_router, prefix="/analytics", tags=["Operational Analytics & KPIs"])
api_router.include_router(triage_router, prefix="/triage", tags=["AI Incident Triage"])
api_router.include_router(spatial_router, prefix="/spatial", tags=["Spatial Proximity Routing"])
api_router.include_router(optimizer_router, prefix="/optimizer", tags=["Algorithmic Dispatch Optimization"])
api_router.include_router(assignment_router, prefix="/assignment", tags=["Worker Assignment & Dispatch"])
