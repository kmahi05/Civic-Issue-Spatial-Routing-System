from fastapi import APIRouter
from app.api.v1.endpoints import (
    health_router,
    triage_router,
    spatial_router,
    optimizer_router,
)

api_router = APIRouter()

# Register sub-routers
api_router.include_router(health_router, tags=["System Health"])
api_router.include_router(triage_router, prefix="/triage", tags=["AI Incident Triage"])
api_router.include_router(spatial_router, prefix="/spatial", tags=["Spatial Proximity Routing"])
api_router.include_router(optimizer_router, prefix="/optimizer", tags=["Algorithmic Dispatch Optimization"])
