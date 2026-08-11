import pytest
from httpx import AsyncClient, ASGITransport
from app.main import app
from app.models.enums import DepartmentType, IssueSeverity
from app.schemas.triage import TriageRequest, TriageResult
from app.services.triage import TriageService, triage_service


def test_triage_schemas_validation():
    """Verify Pydantic schema validation and constraints."""
    valid_res = TriageResult(
        department=DepartmentType.ROADWAYS,
        severity=IssueSeverity.HIGH,
        confidence=0.92,
        reasoning="Pothole damaging vehicle tires",
        title_suggestion="High Severity Pothole",
        extracted_tags=["pothole", "tire"],
        requires_immediate_evacuation=False,
    )
    assert valid_res.department == DepartmentType.ROADWAYS
    assert valid_res.severity == IssueSeverity.HIGH

    # Out-of-range confidence validation
    with pytest.raises(ValueError):
        TriageResult(
            department=DepartmentType.ROADWAYS,
            severity=IssueSeverity.HIGH,
            confidence=1.5,  # Invalid: > 1.0
            reasoning="Test",
            title_suggestion="Test",
        )


@pytest.mark.parametrize(
    "text,expected_dept,expected_sev",
    [
        (
            "Deep pothole on Main St blew my tire and rim",
            DepartmentType.ROADWAYS,
            IssueSeverity.HIGH,
        ),
        (
            "Burst water main flooding the entire street intersection",
            DepartmentType.WATER_SEWAGE,
            IssueSeverity.CRITICAL,
        ),
        (
            "Fallen power line sparking near school entrance",
            DepartmentType.ELECTRICAL_LIGHTING,
            IssueSeverity.CRITICAL,
        ),
        (
            "Dumpster overflowing with rotting trash and garbage",
            DepartmentType.SANITATION,
            IssueSeverity.MEDIUM,
        ),
        (
            "Spray paint graffiti tagging on public bench",
            DepartmentType.SANITATION,
            IssueSeverity.LOW,
        ),
        (
            "Flickering street lamp on quiet corner",
            DepartmentType.ELECTRICAL_LIGHTING,
            IssueSeverity.LOW,
        ),
    ],
)
def test_heuristic_triage_accuracy(text, expected_dept, expected_sev):
    """Verify rule-based deterministic classifier accuracy across departments & severities."""
    service = TriageService()
    result = service._heuristic_triage(text)
    assert result.department == expected_dept
    assert result.severity == expected_sev
    assert result.source == "heuristic_fallback"
    assert len(result.extracted_tags) > 0


def test_parse_llm_json_success():
    """Verify JSON parsing from LLM raw response including markdown code fences."""
    raw_response = """```json
    {
      "department": "water_sewage",
      "severity": "critical",
      "confidence": 0.98,
      "reasoning": "High-pressure municipal water pipe explosion flooding lower subway station.",
      "title_suggestion": "Critical: Water Main Rupture at Subway",
      "extracted_tags": ["water main", "flooding", "subway"],
      "requires_immediate_evacuation": true
    }
    ```"""
    service = TriageService()
    result = service._parse_llm_json(raw_response)
    assert result is not None
    assert result.department == DepartmentType.WATER_SEWAGE
    assert result.severity == IssueSeverity.CRITICAL
    assert result.confidence == 0.98
    assert result.requires_immediate_evacuation is True
    assert result.source == "llm"


def test_parse_llm_json_invalid_enum_handling():
    """Verify that ungrounded/invalid department values return None for safe fallback."""
    raw_invalid = """{
      "department": "alien_defense_division",
      "severity": "extreme_catastrophic",
      "confidence": 0.5
    }"""
    service = TriageService()
    result = service._parse_llm_json(raw_invalid)
    assert result is None


@pytest.mark.asyncio
async def test_triage_api_endpoint():
    """Test the POST /api/v1/triage/classify endpoint."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        payload = {
            "description": "Massive 5-foot sinkhole collapse in the middle of 7th Avenue blocking all lanes.",
            "title": "Giant Sinkhole on 7th Ave",
            "address_hint": "7th Ave & 34th St, NYC",
        }
        response = await client.post("/api/v1/triage/classify", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["department"] == "roadways"
        assert data["severity"] in ["high", "critical"]
        assert data["confidence"] > 0.6
        assert len(data["reasoning"]) > 0
        assert data["source"] in ["llm", "heuristic_fallback"]
