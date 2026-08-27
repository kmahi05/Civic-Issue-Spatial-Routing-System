from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.analytics import AnalyticsOverviewResponse
from app.services.analytics import analytics_service

router = APIRouter()


@router.get(
    "/overview",
    response_model=AnalyticsOverviewResponse,
    status_code=status.HTTP_200_OK,
    summary="Municipal Operations Overview & KPIs",
    description=(
        "Aggregates system-wide civic operations KPIs: incident counts by status and severity, "
        "worker utilization distribution, department breakdowns, and mean time to resolution (MTTR)."
    ),
)
async def get_analytics_overview(
    db: AsyncSession = Depends(get_db),
) -> AnalyticsOverviewResponse:
    return await analytics_service.get_overview(session=db)
