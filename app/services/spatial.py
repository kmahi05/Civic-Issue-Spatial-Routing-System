import math
import re
from typing import List, Tuple, Optional, Any
from sqlalchemy import select, func, cast
from sqlalchemy.ext.asyncio import AsyncSession
from geoalchemy2 import Geography, Geometry
from geoalchemy2.elements import WKTElement, WKBElement
from geoalchemy2.shape import to_shape
from shapely.geometry import Point

from app.core.config import settings
from app.models.enums import WorkerStatus
from app.models.worker import Worker
from app.schemas.spatial import WorkerCandidate

EARTH_RADIUS_KM = 6371.0088


class SpatialService:
    @staticmethod
    def haversine_distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
        """Calculate great-circle geodesic distance in kilometers between two GPS coordinates."""
        phi1 = math.radians(lat1)
        phi2 = math.radians(lat2)
        delta_phi = math.radians(lat2 - lat1)
        delta_lambda = math.radians(lon2 - lon1)

        a = (
            math.sin(delta_phi / 2.0) ** 2
            + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
        )
        c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
        return round(EARTH_RADIUS_KM * c, 3)

    @staticmethod
    def build_point_wkt(longitude: float, latitude: float, srid: int = 4326) -> WKTElement:
        """Create a PostGIS WKTElement Point with SRID."""
        return WKTElement(f"SRID={srid};POINT({longitude:.6f} {latitude:.6f})", srid=srid)

    @staticmethod
    def extract_point_coordinates(geometry_obj: Any) -> Tuple[float, float]:
        """Extract (latitude, longitude) from WKTElement, WKBElement, or Point."""
        if geometry_obj is None:
            return 0.0, 0.0

        if isinstance(geometry_obj, WKTElement):
            wkt_str = str(geometry_obj.data)
            match = re.search(r"POINT\s*\(\s*([-\d\.]+)\s+([-\d\.]+)\s*\)", wkt_str, re.IGNORECASE)
            if match:
                lon = float(match.group(1))
                lat = float(match.group(2))
                return lat, lon

        if isinstance(geometry_obj, WKBElement):
            shape = to_shape(geometry_obj)
            if isinstance(shape, Point):
                return shape.y, shape.x

        if isinstance(geometry_obj, Point):
            return geometry_obj.y, geometry_obj.x

        # Fallback string parsing
        wkt_str = str(geometry_obj)
        match = re.search(r"POINT\s*\(\s*([-\d\.]+)\s+([-\d\.]+)\s*\)", wkt_str, re.IGNORECASE)
        if match:
            return float(match.group(2)), float(match.group(1))

        return 0.0, 0.0

    async def find_candidate_workers(
        self,
        session: AsyncSession,
        incident_lat: float,
        incident_lon: float,
        department_id: int,
        radius_km: Optional[float] = None,
        expand_if_empty: bool = True,
        status_filter: WorkerStatus = WorkerStatus.AVAILABLE,
    ) -> List[WorkerCandidate]:
        """Query nearest available qualified workers using PostGIS spatial geography queries."""
        current_radius = radius_km or settings.DEFAULT_SEARCH_RADIUS_KM
        incident_wkt = f"SRID=4326;POINT({incident_lon:.6f} {incident_lat:.6f})"
        incident_geom = func.ST_GeomFromEWKT(incident_wkt)
        incident_geog = cast(incident_geom, Geography)

        # Build PostGIS query calculating geodesic distance in kilometers
        worker_geog = cast(Worker.location, Geography)
        distance_km_expr = (func.ST_Distance(worker_geog, incident_geog) / 1000.0).label("distance_km")

        # Query 1: Filter by department, status, and ST_DWithin radius
        radius_meters = current_radius * 1000.0
        stmt = (
            select(Worker, distance_km_expr)
            .where(
                Worker.department_id == department_id,
                Worker.status == status_filter,
                func.ST_DWithin(worker_geog, incident_geog, radius_meters),
            )
            .order_by("distance_km")
        )

        result = await session.execute(stmt)
        rows = result.all()

        # If no candidates in radius and expansion requested, expand search radius
        if not rows and expand_if_empty and current_radius < settings.MAX_SEARCH_RADIUS_KM:
            expanded_radius_meters = settings.MAX_SEARCH_RADIUS_KM * 1000.0
            expanded_stmt = (
                select(Worker, distance_km_expr)
                .where(
                    Worker.department_id == department_id,
                    Worker.status == status_filter,
                    func.ST_DWithin(worker_geog, incident_geog, expanded_radius_meters),
                )
                .order_by("distance_km")
            )
            result = await session.execute(expanded_stmt)
            rows = result.all()

        candidates: List[WorkerCandidate] = []
        for worker, dist_km in rows:
            w_lat, w_lon = self.extract_point_coordinates(worker.location)
            candidates.append(
                WorkerCandidate(
                    worker_id=worker.id,
                    name=worker.name,
                    phone=worker.phone,
                    department_id=worker.department_id,
                    status=worker.status,
                    latitude=w_lat,
                    longitude=w_lon,
                    distance_km=round(float(dist_km), 3),
                )
            )

        return candidates


# Singleton service instance
spatial_service = SpatialService()
