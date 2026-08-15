from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.schemas.spatial import SpatialQueryRequest, SpatialQueryResponse, Coordinate
from app.services.spatial import spatial_service

router = APIRouter()


@router.post(
    "/candidates",
    response_model=SpatialQueryResponse,
    status_code=status.HTTP_200_OK,
    summary="Query Nearest Qualified Field Workers",
    description=(
        "Executes a PostGIS spatial distance calculation (ST_Distance / ST_DWithin on geography) "
        "to find available workers matching the specified department within the given radius."
    ),
)
async def get_candidate_workers(
    payload: SpatialQueryRequest,
    db: AsyncSession = Depends(get_db),
) -> SpatialQueryResponse:
    candidates = await spatial_service.find_candidate_workers(
        session=db,
        incident_lat=payload.latitude,
        incident_lon=payload.longitude,
        department_id=payload.department_id,
        radius_km=payload.radius_km,
        expand_if_empty=payload.expand_if_empty or True,
    )

    return SpatialQueryResponse(
        incident_location=Coordinate(
            latitude=payload.latitude,
            longitude=payload.longitude,
        ),
        department_id=payload.department_id,
        search_radius_km=payload.radius_km or 15.0,
        total_candidates=len(candidates),
        candidates=candidates,
    )
