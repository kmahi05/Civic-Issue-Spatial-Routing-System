import pytest
from app.models.enums import DepartmentType, IssueSeverity, IssueStatus
from app.scripts.seed import (
    random_coord,
    create_point_wkt,
    DEPARTMENTS_DATA,
    SAMPLE_ISSUES_RAW,
    LAT_MIN,
    LAT_MAX,
    LON_MIN,
    LON_MAX,
)


def test_random_coord_bounds():
    """Verify that random coordinates fall strictly within the municipal bounding box."""
    for _ in range(100):
        lat, lon = random_coord()
        assert LAT_MIN <= lat <= LAT_MAX, f"Latitude {lat} out of bounds [{LAT_MIN}, {LAT_MAX}]"
        assert LON_MIN <= lon <= LON_MAX, f"Longitude {lon} out of bounds [{LON_MIN}, {LON_MAX}]"


def test_create_point_wkt():
    """Verify that WKT element formatting matches PostGIS SRID 4326 format."""
    wkt = create_point_wkt(-73.985130, 40.748817)
    assert wkt.srid == 4326
    assert "POINT(-73.985130 40.748817)" in wkt.data or "SRID=4326" in wkt.data


def test_departments_seed_data_integrity():
    """Verify that all 4 defined DepartmentTypes are represented in the seed data."""
    dept_codes = {d["code"] for d in DEPARTMENTS_DATA}
    expected_codes = {
        DepartmentType.ROADWAYS,
        DepartmentType.SANITATION,
        DepartmentType.WATER_SEWAGE,
        DepartmentType.ELECTRICAL_LIGHTING,
    }
    assert dept_codes == expected_codes
    for dept in DEPARTMENTS_DATA:
        assert len(dept["name"]) > 0
        assert len(dept["description"]) > 0


def test_sample_issues_raw_data_integrity():
    """Verify that sample issues cover multiple severities and have triage metadata."""
    assert len(SAMPLE_ISSUES_RAW) >= 10

    severities = {issue["severity"] for issue in SAMPLE_ISSUES_RAW}
    assert IssueSeverity.CRITICAL in severities
    assert IssueSeverity.HIGH in severities
    assert IssueSeverity.MEDIUM in severities
    assert IssueSeverity.LOW in severities

    for issue in SAMPLE_ISSUES_RAW:
        assert issue["title"]
        assert len(issue["raw_description"]) > 15
        assert isinstance(issue["dept_code"], DepartmentType)
        assert isinstance(issue["severity"], IssueSeverity)
        assert isinstance(issue["status"], IssueStatus)
        assert 0.0 <= issue["confidence"] <= 1.0
        assert issue["reasoning"]
        # Check coordinate bounds
        assert LAT_MIN - 0.05 <= issue["lat"] <= LAT_MAX + 0.05
        assert LON_MIN - 0.05 <= issue["lon"] <= LON_MAX + 0.05
