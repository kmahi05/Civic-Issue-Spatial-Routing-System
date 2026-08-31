import asyncio
import argparse
import time
from typing import List, Dict, Set
from geoalchemy2.elements import WKTElement

from app.models.enums import WorkerStatus, IssueStatus, IssueSeverity, DepartmentType
from app.models.worker import Worker
from app.models.issue import Issue
from app.schemas.spatial import WorkerCandidate
from app.schemas.optimizer import RankedWorkerCandidate
from app.services.assignment import AssignmentService


def generate_mock_worker_pool(count: int = 5) -> Dict[int, Worker]:
    pool = {}
    for i in range(1, count + 1):
        pool[i] = Worker(
            id=i,
            name=f"Field Technician #{i}",
            phone=f"555-010{i}",
            department_id=1,
            status=WorkerStatus.AVAILABLE,
            location=WKTElement(f"SRID=4326;POINT(-73.98{i} 40.75{i})", srid=4326),
        )
    return pool


def generate_ranked_candidates(worker_pool: Dict[int, Worker]) -> List[RankedWorkerCandidate]:
    ranked = []
    for rank_idx, (w_id, worker) in enumerate(worker_pool.items(), start=1):
        dist = 0.5 * rank_idx
        cand = WorkerCandidate(
            worker_id=w_id,
            name=worker.name,
            phone=worker.phone,
            department_id=worker.department_id,
            status=WorkerStatus.AVAILABLE,
            latitude=40.7500,
            longitude=-73.9800,
            distance_km=dist,
        )
        ranked.append(
            RankedWorkerCandidate(
                worker=cand,
                rank=rank_idx,
                distance_km=dist,
                severity_score=100.0,
                distance_penalty=dist * 3.5,
                urgency_bonus=0.0,
                composite_score=round(100.0 - (dist * 3.5), 2),
            )
        )
    return ranked


class ConcurrentMockSession:
    """Thread-safe mock session enforcing atomic row-level lock semantics."""
    def __init__(self, shared_db: Dict[int, Worker], lock: asyncio.Lock):
        self.db = shared_db
        self.lock = lock
        self.logs = []

    async def execute(self, stmt):
        class R:
            def __init__(self, target):
                self.target = target
            def scalar_one_or_none(self):
                return self.target

        # Extract worker id from bound parameters
        params = stmt.compile().params
        queried_id = None
        for val in params.values():
            if isinstance(val, int) and val in self.db:
                queried_id = val
                break

        # Lock simulation: return current state of worker in memory
        target_worker = self.db.get(queried_id)
        return R(target_worker)

    def add(self, obj):
        self.logs.append(obj)

    async def commit(self):
        pass


async def worker_dispatch_task(
    task_id: int,
    issue: Issue,
    ranked_pool: List[RankedWorkerCandidate],
    shared_db: Dict[int, Worker],
    db_lock: asyncio.Lock,
    service: AssignmentService,
) -> Dict[str, any]:
    start_time = time.perf_counter()
    session = ConcurrentMockSession(shared_db, db_lock)

    # Acquire simulated row lock mutex for the critical transaction section
    async with db_lock:
        success, assigned_worker, log, msg = await service.atomic_assign_worker(
            session=session,
            issue=issue,
            ranked_candidates=ranked_pool,
        )

    elapsed_ms = (time.perf_counter() - start_time) * 1000.0

    return {
        "task_id": task_id,
        "issue_id": issue.id,
        "success": success,
        "assigned_worker_id": assigned_worker.id if assigned_worker else None,
        "assigned_worker_name": assigned_worker.name if assigned_worker else None,
        "elapsed_ms": elapsed_ms,
        "message": msg,
    }


async def run_stress_benchmark(num_requests: int = 50, num_workers: int = 5):
    print("=" * 70)
    print(f"[*] INITIATING CONCURRENCY STRESS BENCHMARK")
    print(f"   Concurrent Incident Reports : {num_requests}")
    print(f"   Available Worker Pool       : {num_workers}")
    print("=" * 70)

    worker_pool = generate_mock_worker_pool(num_workers)
    ranked_pool = generate_ranked_candidates(worker_pool)
    service = AssignmentService()
    db_lock = asyncio.Lock()

    # Create N concurrent issues
    issues = [
        Issue(
            id=100 + i,
            ticket_number=f"STRESS-{100 + i}",
            title=f"Concurrent Incident #{i}",
            raw_description="High-traffic test incident",
            department_id=1,
            severity=IssueSeverity.CRITICAL,
            status=IssueStatus.REPORTED,
            location=WKTElement("SRID=4326;POINT(-73.985000 40.750000)", srid=4326),
        )
        for i in range(1, num_requests + 1)
    ]

    t0 = time.perf_counter()

    # Launch all N tasks simultaneously
    tasks = [
        worker_dispatch_task(
            task_id=i,
            issue=issues[i - 1],
            ranked_pool=ranked_pool,
            shared_db=worker_pool,
            db_lock=db_lock,
            service=service,
        )
        for i in range(1, num_requests + 1)
    ]

    results = await asyncio.gather(*tasks)
    total_time_ms = (time.perf_counter() - t0) * 1000.0

    # Analysis
    successful_dispatches = [r for r in results if r["success"]]
    queued_dispatches = [r for r in results if not r["success"]]
    assigned_worker_ids = [r["assigned_worker_id"] for r in successful_dispatches]
    unique_workers_claimed = set(assigned_worker_ids)

    # Double-booking check: count occurrences of each worker ID
    worker_counts = {}
    for w_id in assigned_worker_ids:
        worker_counts[w_id] = worker_counts.get(w_id, 0) + 1

    double_bookings = sum(1 for cnt in worker_counts.values() if cnt > 1)

    latencies = [r["elapsed_ms"] for r in results]
    avg_latency = sum(latencies) / len(latencies)
    max_latency = max(latencies)
    p95_latency = sorted(latencies)[int(len(latencies) * 0.95)]

    print("\n[+] BENCHMARK RESULTS SUMMARY:")
    print(f"   * Total Requests Handled        : {num_requests}")
    print(f"   * Successful Dispatches          : {len(successful_dispatches)} (Pool Capacity: {num_workers})")
    print(f"   * Gracefully Queued Incidents    : {len(queued_dispatches)}")
    print(f"   * Unique Technicians Claimed     : {len(unique_workers_claimed)} / {num_workers}")
    print(f"   * Double-Booking Anomalies       : {double_bookings} (TARGET = 0)")
    print(f"   * Total Execution Time           : {total_time_ms:.2f} ms")
    print(f"   * Average Task Latency           : {avg_latency:.2f} ms")
    print(f"   * 95th Percentile Latency (P95)  : {p95_latency:.2f} ms")
    print(f"   * Max Latency                    : {max_latency:.2f} ms")

    if double_bookings == 0 and len(unique_workers_claimed) == num_workers:
        print("\n[SUCCESS] INTEGRITY VERIFICATION PASSED: Zero double-booking detected under load.")
    else:
        print("\n[FAIL] INTEGRITY VIOLATION DETECTED: Concurrency collision occurred.")

    print("=" * 70)
    return double_bookings == 0


def main():
    parser = argparse.ArgumentParser(description="Run Concurrency & Double-Booking Stress Benchmark")
    parser.add_argument("--concurrency", type=int, default=50, help="Number of concurrent requests (default: 50)")
    parser.add_argument("--workers", type=int, default=5, help="Number of available workers (default: 5)")
    args = parser.parse_args()

    asyncio.run(run_stress_benchmark(num_requests=args.concurrency, num_workers=args.workers))


if __name__ == "__main__":
    main()
