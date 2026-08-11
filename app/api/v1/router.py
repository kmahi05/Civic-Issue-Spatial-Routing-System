from fastapi import APIRouter
from app.api.v1.endpoints import health_router, triage_router

api_router = APIRouter()

# Register sub-routers
api_router.include_router(health_router, tags=["System Health"])
api_router.include_router(triage_router, prefix="/triage", tags=["AI Incident Triage"])
