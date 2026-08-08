from geoalchemy2.elements import WKTElement
from geoalchemy2.types import Geometry
from app.models import (
    Base,
    Department,
    Worker,
    Issue,
    DispatchLog,
    DepartmentType,
    WorkerStatus,
    IssueSeverity,
    IssueStatus,
)


def test_models_metadata_registration():
    """Verify that all tables are correctly registered in SQLAlchemy Base metadata."""
    table_names = set(Base.metadata.tables.keys())
    expected_tables = {"departments", "workers", "issues", "dispatch_logs"}
    assert expected_tables.issubset(table_names), f"Missing tables: {expected_tables - table_names}"


def test_worker_model_geometry_and_enums():
    """Verify Worker model has proper geometry column and enum defaults."""
    worker_table = Base.metadata.tables["workers"]
    assert "location" in worker_table.columns
    loc_col = worker_table.columns["location"]
    assert isinstance(loc_col.type, Geometry)
    assert loc_col.type.geometry_type == "POINT"
    assert loc_col.type.srid == 4326

    # Test Python instantiation with WKT point
    point_wkt = "SRID=4326;POINT(-73.985130 40.748817)"
    worker = Worker(
        id=1,
        name="Officer Alice",
        phone="555-0100",
        department_id=1,
        status=WorkerStatus.AVAILABLE,
        location=WKTElement(point_wkt, srid=4326),
    )
    assert worker.name == "Officer Alice"
    assert worker.status == WorkerStatus.AVAILABLE
    assert worker.location.srid == 4326


def test_issue_model_geometry_and_triage_fields():
    """Verify Issue model geometry, status, and AI triage metadata."""
    issue_table = Base.metadata.tables["issues"]
    assert "location" in issue_table.columns
    loc_col = issue_table.columns["location"]
    assert isinstance(loc_col.type, Geometry)
    assert loc_col.type.geometry_type == "POINT"
    assert loc_col.type.srid == 4326

    point_wkt = "SRID=4326;POINT(-73.985500 40.748400)"
    issue = Issue(
        id=1,
        ticket_number="CIVIC-2026-0001",
        title="Severe Pothole on Main St",
        raw_description="Deep pothole causing vehicle damage and traffic hazard.",
        department_id=1,
        severity=IssueSeverity.HIGH,
        status=IssueStatus.REPORTED,
        location=WKTElement(point_wkt, srid=4326),
        triage_confidence=0.95,
        triage_reasoning="Report describes physical road damage posing immediate vehicular danger.",
    )
    assert issue.ticket_number == "CIVIC-2026-0001"
    assert issue.severity == IssueSeverity.HIGH
    assert issue.status == IssueStatus.REPORTED
    assert issue.triage_confidence == 0.95


def test_dispatch_log_model():
    """Verify DispatchLog model tracking spatial distance and priority score."""
    log = DispatchLog(
        id=1,
        issue_id=1,
        worker_id=1,
        calculated_distance_km=1.42,
        priority_score=87.5,
        notes="Automated dispatch by spatial proximity optimizer",
    )
    assert log.calculated_distance_km == 1.42
    assert log.priority_score == 87.5
    assert "notes" in repr(log) or "dist_km=1.42" in repr(log)


def test_department_model():
    """Verify Department model structure."""
    dept = Department(
        id=1,
        name="Roadways & Infrastructure",
        code=DepartmentType.ROADWAYS,
        description="Handles road maintenance, potholes, and surface repair.",
    )
    assert dept.code == DepartmentType.ROADWAYS
    assert "Roadways" in dept.name
