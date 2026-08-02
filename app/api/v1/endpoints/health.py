from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
from app.core.config import settings
from app.db.session import get_db
from app.schemas.health import HealthResponse

router = APIRouter()


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="System Health Check",
    description="Returns the current operational status of the service and database.",
)
async def check_health(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    db_status = "connected"
    try:
        # Check PostGIS extension and database connectivity
        result = await db.execute(text("SELECT PostGIS_Version();"))
        postgis_ver = result.scalar()
        if postgis_ver:
            db_status = f"connected (PostGIS {postgis_ver})"
    except Exception as e:
        db_status = f"unreachable: {str(e)}"

    return HealthResponse(
        status="healthy" if "unreachable" not in db_status else "degraded",
        app_name=settings.PROJECT_NAME,
        version=settings.VERSION,
        database_status=db_status,
    )
