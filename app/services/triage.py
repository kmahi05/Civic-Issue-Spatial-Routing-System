import json
import re
from typing import Optional, List, Dict, Tuple
import httpx

from app.core.config import settings
from app.models.enums import DepartmentType, IssueSeverity
from app.schemas.triage import TriageResult

SYSTEM_PROMPT = """You are an expert Municipal Incident Dispatch & Triage AI for a municipal government.
Your task is to analyze natural language civic incident complaints submitted by citizens, determine the responsible municipal department, assess the severity level, and produce a standardized JSON output.

### STRICT RULES & GROUNDING:
1. You MUST assign EXACTLY ONE of the following grounded department enum values:
   - "roadways": Potholes, damaged asphalt, sinkholes, cracked sidewalks, road debris, road markings, damaged curbs.
   - "sanitation": Illegal dumping, overflowing dumpsters, trash piles, litter, hazardous waste, dead animals, biohazards.
   - "water_sewage": Burst water mains, leaking fire hydrants, sewer backups, clogged storm drains, localized street flooding.
   - "electrical_lighting": Fallen/sparking power lines, traffic light outages, flickering streetlights, exposed wires, blackout.

2. You MUST assign EXACTLY ONE of the following severity enum values:
   - "critical": Imminent danger to human life, catastrophic structural collapse, active electrical sparks/fires, major water main bursts flooding subways/transit, complete intersection signal failures.
   - "high": Substantial property or vehicle damage (e.g. flat tires, bumper damage), hazardous chemical leakage, storm drain ponding across traffic lanes.
   - "medium": Pedestrian trip hazards (uneven sidewalk), overflowing trash bins, loose hydrant cap spraying water, minor road cracks.
   - "low": Cosmetic issues, graffiti, single flickering street lamp on quiet street, non-hazardous litter.

3. Output ONLY a valid, parseable JSON object matching this exact schema:
{
  "department": "<roadways|sanitation|water_sewage|electrical_lighting>",
  "severity": "<low|medium|high|critical>",
  "confidence": <float between 0.0 and 1.0>,
  "reasoning": "<concise 1-2 sentence explanation of the categorization>",
  "title_suggestion": "<standardized concise title, max 60 chars>",
  "extracted_tags": ["<tag1>", "<tag2>"],
  "requires_immediate_evacuation": <true|false>
}
"""

DEPARTMENT_KEYWORDS: Dict[DepartmentType, List[Tuple[str, int]]] = {
    DepartmentType.ELECTRICAL_LIGHTING: [
        ("traffic light", 4), ("traffic signal", 4), ("street lamp", 4), ("streetlight", 4),
        ("street light", 4), ("power line", 4), ("powerline", 4), ("sparking", 3),
        ("exposed wire", 4), ("live wire", 4), ("electric", 2), ("electrical", 2),
        ("blackout", 3), ("transformer", 3), ("lamp", 2), ("wire", 2), ("spark", 2),
    ],
    DepartmentType.WATER_SEWAGE: [
        ("water main", 4), ("fire hydrant", 4), ("storm drain", 4), ("sewer backup", 4),
        ("storm sewer", 4), ("sewage", 3), ("hydrant", 3), ("geyser", 3),
        ("water pipe", 3), ("flooding", 3), ("flood", 2), ("stormwater", 3),
        ("drain", 2), ("leak", 2), ("leaking", 2), ("pipe", 2), ("water", 1),
    ],
    DepartmentType.SANITATION: [
        ("illegal dumping", 4), ("dumpster", 3), ("dumping", 3), ("garbage", 3),
        ("trash", 3), ("biohazard", 4), ("chemical drum", 4), ("toxic", 3),
        ("litter", 2), ("waste", 2), ("debris", 2), ("graffiti", 3), ("rotting", 2),
        ("dead animal", 4),
    ],
    DepartmentType.ROADWAYS: [
        ("sinkhole", 4), ("pothole", 4), ("cracked sidewalk", 4), ("asphalt", 3),
        ("pavement", 3), ("crater", 3), ("road collapse", 4), ("curb", 2),
        ("sidewalk", 2), ("speed bump", 3), ("concrete slab", 3), ("road", 1),
        ("street", 1), ("lane", 1), ("highway", 2),
    ],
}

SEVERITY_KEYWORDS: Dict[IssueSeverity, List[Tuple[str, int]]] = {
    IssueSeverity.CRITICAL: [
        ("explosion", 5), ("exploded", 5), ("live wire", 5), ("sparking continuously", 5),
        ("sparking", 4), ("fire", 4), ("burst water main", 5), ("burst", 4),
        ("sinkhole", 5), ("road collapse", 5), ("flooding into subway", 5),
        ("electrocution", 5), ("emergency", 4), ("lethal", 4), ("imminent danger", 4),
    ],
    IssueSeverity.HIGH: [
        ("flat tire", 4), ("flat tires", 4), ("rims", 3), ("damaged rims", 4),
        ("dead traffic light", 4), ("traffic lights are completely dark", 5),
        ("toxic warning", 4), ("chemical", 3), ("swerving", 3), ("deep pothole", 4),
        ("6 inches deep", 4), ("dark intersection", 4), ("leaking strong-smelling", 4),
    ],
    IssueSeverity.MEDIUM: [
        ("overflowing", 3), ("dumpster overflowing", 4), ("cracked sidewalk", 3),
        ("tripping", 3), ("spraying water", 3), ("loose", 2), ("uneven", 2),
        ("trip and fall", 3), ("pooling", 2), ("litter", 2),
    ],
    IssueSeverity.LOW: [
        ("flickering", 4), ("graffiti", 4), ("tagging", 4), ("spray paint", 4),
        ("cosmetic", 4), ("strobing", 3), ("slow drip", 2), ("single lamp", 3),
    ],
}


class TriageService:
    def __init__(self):
        self.api_key = settings.OPENROUTER_API_KEY
        self.base_url = settings.OPENROUTER_BASE_URL
        self.model = settings.OPENROUTER_MODEL

    async def classify_issue(
        self,
        description: str,
        title: Optional[str] = None,
        address_hint: Optional[str] = None,
    ) -> TriageResult:
        """Classify a civic incident using OpenRouter LLM with heuristic fallback."""
        text_to_analyze = description
        if title:
            text_to_analyze = f"{title}: {text_to_analyze}"
        if address_hint:
            text_to_analyze = f"{text_to_analyze} (Location: {address_hint})"

        # If an OpenRouter API key is configured (and not dummy mock), attempt LLM triage
        if self.api_key and self.api_key not in ("your_openrouter_api_key_here", "mock_key_for_dev", ""):
            llm_result = await self._call_openrouter(text_to_analyze)
            if llm_result:
                return llm_result

        # Fallback to deterministic heuristic triage
        return self._heuristic_triage(description, title)

    async def _call_openrouter(self, text_content: str) -> Optional[TriageResult]:
        """Make an asynchronous HTTP request to OpenRouter API."""
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "Civic Issue Spatial Routing System",
        }
        payload = {
            "model": self.model,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"Citizen Report: \"{text_content}\""},
            ],
            "response_format": {"type": "json_object"},
            "temperature": 0.1,
            "max_tokens": 500,
        }

        try:
            async with httpx.AsyncClient(timeout=12.0) as client:
                response = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=payload,
                )
                if response.status_code == 200:
                    data = response.json()
                    raw_content = data["choices"][0]["message"]["content"]
                    return self._parse_llm_json(raw_content)
                else:
                    print(f"OpenRouter API returned status {response.status_code}: {response.text}")
                    return None
        except Exception as e:
            print(f"OpenRouter API request failed: {e}. Executing heuristic fallback.")
            return None

    def _parse_llm_json(self, raw_json_str: str) -> Optional[TriageResult]:
        """Extract and validate JSON response into a strict TriageResult object."""
        try:
            match = re.search(r"\{[\s\S]*\}", raw_json_str)
            if not match:
                return None

            data = json.loads(match.group(0))

            dept_str = str(data.get("department", "")).lower()
            sev_str = str(data.get("severity", "")).lower()

            department = DepartmentType(dept_str)
            severity = IssueSeverity(sev_str)
            confidence = float(data.get("confidence", 0.90))
            reasoning = str(data.get("reasoning", "Classified by OpenRouter LLM."))
            title_suggestion = str(data.get("title_suggestion", "Municipal Incident"))[:255]
            extracted_tags = list(data.get("extracted_tags", []))
            requires_evac = bool(data.get("requires_immediate_evacuation", False))

            return TriageResult(
                department=department,
                severity=severity,
                confidence=min(max(confidence, 0.0), 1.0),
                reasoning=reasoning,
                title_suggestion=title_suggestion,
                extracted_tags=extracted_tags,
                requires_immediate_evacuation=requires_evac,
                source="llm",
            )
        except Exception as err:
            print(f"Failed to parse LLM JSON payload: {err}")
            return None

    def _heuristic_triage(self, description: str, title: Optional[str] = None) -> TriageResult:
        """Deterministic keyword-based classification fallback."""
        text_lower = f"{title or ''} {description}".lower()

        # 1. Department scoring
        dept_scores: Dict[DepartmentType, int] = {dept: 0 for dept in DepartmentType}
        matched_tags: List[str] = []

        for dept, weighted_kws in DEPARTMENT_KEYWORDS.items():
            for kw, weight in weighted_kws:
                if re.search(rf"\b{re.escape(kw)}\b", text_lower):
                    dept_scores[dept] += weight
                    if kw not in matched_tags:
                        matched_tags.append(kw)

        # Select highest scored department or default to roadways
        best_dept = max(dept_scores, key=dept_scores.get)
        if dept_scores[best_dept] == 0:
            best_dept = DepartmentType.ROADWAYS

        # 2. Severity scoring
        sev_scores: Dict[IssueSeverity, int] = {sev: 0 for sev in IssueSeverity}
        for sev, weighted_kws in SEVERITY_KEYWORDS.items():
            for kw, weight in weighted_kws:
                if re.search(rf"\b{re.escape(kw)}\b", text_lower):
                    sev_scores[sev] += weight

        # Pick highest scoring severity (prioritizing critical/high if scores are tied)
        best_sev = IssueSeverity.MEDIUM
        max_sev_score = 0
        for sev in [IssueSeverity.CRITICAL, IssueSeverity.HIGH, IssueSeverity.MEDIUM, IssueSeverity.LOW]:
            if sev_scores[sev] > max_sev_score:
                max_sev_score = sev_scores[sev]
                best_sev = sev

        # 3. Confidence estimation
        total_hits = sum(dept_scores.values()) + sum(sev_scores.values())
        confidence = min(0.68 + (total_hits * 0.03), 0.96)

        # 4. Generate title & rationale
        title_suggestion = title or self._generate_title(best_dept, best_sev, matched_tags)
        reasoning = (
            f"Heuristic classifier matched department '{best_dept.value}' "
            f"and severity '{best_sev.value}' based on civic keywords ({', '.join(matched_tags[:4])})."
        )
        requires_evac = best_sev == IssueSeverity.CRITICAL and any(
            w in text_lower for w in ["explosion", "fire", "live wire", "collapse"]
        )

        return TriageResult(
            department=best_dept,
            severity=best_sev,
            confidence=round(confidence, 2),
            reasoning=reasoning,
            title_suggestion=title_suggestion,
            extracted_tags=matched_tags[:6],
            requires_immediate_evacuation=requires_evac,
            source="heuristic_fallback",
        )

    def _generate_title(self, dept: DepartmentType, sev: IssueSeverity, tags: List[str]) -> str:
        primary_tag = tags[0].title() if tags else "Incident"
        dept_name = dept.value.replace("_", " ").title()
        return f"{sev.value.upper()}: {primary_tag} reported in {dept_name}"


# Singleton service instance
triage_service = TriageService()
