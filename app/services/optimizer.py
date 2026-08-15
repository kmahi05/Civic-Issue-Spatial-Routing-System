from typing import List, Optional, Tuple, Dict
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.enums import IssueSeverity
from app.schemas.spatial import WorkerCandidate
from app.schemas.optimizer import (
    OptimizationWeights,
    RankedWorkerCandidate,
    OptimizationResult,
)
from app.services.spatial import spatial_service

SEVERITY_BASE_SCORES: Dict[IssueSeverity, float] = {
    IssueSeverity.CRITICAL: 100.0,
    IssueSeverity.HIGH: 75.0,
    IssueSeverity.MEDIUM: 50.0,
    IssueSeverity.LOW: 25.0,
}


class DispatchOptimizer:
    def __init__(self, default_weights: Optional[OptimizationWeights] = None):
        self.default_weights = default_weights or OptimizationWeights()

    def calculate_candidate_score(
        self,
        candidate: WorkerCandidate,
        severity: IssueSeverity,
        confidence: float = 0.90,
        requires_immediate_evacuation: bool = False,
        weights: Optional[OptimizationWeights] = None,
    ) -> Tuple[float, Dict[str, float]]:
        """Calculate composite dispatch priority score and component breakdown for a candidate."""
        w = weights or self.default_weights

        # 1. Base severity component adjusted by AI confidence
        base_sev = SEVERITY_BASE_SCORES.get(severity, 50.0)
        # Scaled by confidence (minimum 0.70 factor to avoid over-penalizing)
        conf_factor = max(0.70, min(confidence, 1.0))
        severity_score = round(base_sev * w.severity_weight * conf_factor, 2)

        # 2. Distance decay penalty
        distance_penalty = round(candidate.distance_km * w.distance_decay_factor, 2)

        # 3. Emergency / Evacuation bonus
        urgency_bonus = round(w.emergency_bonus if requires_immediate_evacuation else 0.0, 2)

        # 4. Composite suitability score
        raw_composite = severity_score + urgency_bonus - distance_penalty
        composite_score = round(max(0.0, raw_composite), 2)

        breakdown = {
            "base_severity_score": base_sev,
            "confidence_factor": round(conf_factor, 2),
            "severity_score": severity_score,
            "distance_km": candidate.distance_km,
            "distance_penalty": distance_penalty,
            "urgency_bonus": urgency_bonus,
            "composite_score": composite_score,
        }

        return composite_score, breakdown

    def rank_candidates(
        self,
        candidates: List[WorkerCandidate],
        severity: IssueSeverity,
        confidence: float = 0.90,
        requires_immediate_evacuation: bool = False,
        weights: Optional[OptimizationWeights] = None,
    ) -> OptimizationResult:
        """Score, rank, and identify the optimal candidate from a pool of workers."""
        if not candidates:
            return OptimizationResult(
                best_candidate=None,
                all_ranked_candidates=[],
                total_evaluated=0,
                dispatch_recommended=False,
                optimization_summary="No available qualified workers found within the operational search radius.",
            )

        scored_candidates: List[Tuple[float, WorkerCandidate, Dict[str, float]]] = []
        for cand in candidates:
            score, breakdown = self.calculate_candidate_score(
                candidate=cand,
                severity=severity,
                confidence=confidence,
                requires_immediate_evacuation=requires_immediate_evacuation,
                weights=weights,
            )
            scored_candidates.append((score, cand, breakdown))

        # Sort: Primary by composite_score DESC, Secondary by distance_km ASC (tie-breaker)
        scored_candidates.sort(key=lambda item: (-item[0], item[1].distance_km))

        ranked_list: List[RankedWorkerCandidate] = []
        for rank_idx, (score, cand, breakdown) in enumerate(scored_candidates, start=1):
            ranked_list.append(
                RankedWorkerCandidate(
                    worker=cand,
                    rank=rank_idx,
                    distance_km=cand.distance_km,
                    severity_score=breakdown["severity_score"],
                    distance_penalty=breakdown["distance_penalty"],
                    urgency_bonus=breakdown["urgency_bonus"],
                    composite_score=score,
                    score_breakdown=breakdown,
                )
            )

        best = ranked_list[0]
        summary = (
            f"Ranked 1: Selected '{best.worker.name}' ({best.distance_km:.2f} km away) "
            f"with priority score {best.composite_score:.1f} for {severity.value.upper()} priority incident."
        )

        return OptimizationResult(
            best_candidate=best,
            all_ranked_candidates=ranked_list,
            total_evaluated=len(ranked_list),
            dispatch_recommended=True,
            optimization_summary=summary,
        )

    async def optimize_dispatch_from_db(
        self,
        session: AsyncSession,
        incident_lat: float,
        incident_lon: float,
        department_id: int,
        severity: IssueSeverity,
        confidence: float = 0.90,
        requires_immediate_evacuation: bool = False,
        radius_km: Optional[float] = None,
        weights: Optional[OptimizationWeights] = None,
    ) -> OptimizationResult:
        """End-to-end spatial retrieval and multi-factor ranking directly against PostGIS."""
        candidates = await spatial_service.find_candidate_workers(
            session=session,
            incident_lat=incident_lat,
            incident_lon=incident_lon,
            department_id=department_id,
            radius_km=radius_km,
            expand_if_empty=True,
        )

        return self.rank_candidates(
            candidates=candidates,
            severity=severity,
            confidence=confidence,
            requires_immediate_evacuation=requires_immediate_evacuation,
            weights=weights,
        )


# Singleton optimizer instance
dispatch_optimizer = DispatchOptimizer()
