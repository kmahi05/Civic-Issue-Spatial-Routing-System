import asyncio
import argparse
import random
from datetime import datetime, timezone, timedelta
from typing import List, Dict, Any
from sqlalchemy import select, delete, text
from sqlalchemy.ext.asyncio import AsyncSession
from geoalchemy2.elements import WKTElement

from app.db.session import AsyncSessionLocal, engine
from app.models.base import Base
from app.models.enums import DepartmentType, WorkerStatus, IssueSeverity, IssueStatus
from app.models.department import Department
from app.models.worker import Worker
from app.models.issue import Issue
from app.models.dispatch_log import DispatchLog

# NYC Reference Bounding Box
LAT_MIN, LAT_MAX = 40.7050, 40.8150
LON_MIN, LON_MAX = -74.0120, -73.9350

DEPARTMENTS_DATA = [
    {
        "name": "Roadways & Infrastructure",
        "code": DepartmentType.ROADWAYS,
        "description": "Responsible for street repairs, pothole patching, asphalt resurfacing, and road hazard remediation.",
    },
    {
        "name": "Sanitation & Waste Management",
        "code": DepartmentType.SANITATION,
        "description": "Handles municipal refuse, illegal dumping, hazardous debris cleanup, and public recycling facilities.",
    },
    {
        "name": "Water & Sewage Services",
        "code": DepartmentType.WATER_SEWAGE,
        "description": "Maintains municipal water mains, fire hydrants, sewer lines, stormwater drainage, and flood control.",
    },
    {
        "name": "Electrical & Public Lighting",
        "code": DepartmentType.ELECTRICAL_LIGHTING,
        "description": "Operates and repairs municipal street lights, traffic signals, exposed wiring, and power infrastructure.",
    },
]

FIRST_NAMES = [
    "James", "Marcus", "Elena", "Sophia", "David", "Aaliyah", "Carlos", "Fatima",
    "Liam", "Maya", "Darius", "Chloe", "Alexander", "Zoe", "Mateo", "Priya",
    "Gabriel", "Amina", "Lucas", "Isabella", "Kai", "Nadia", "Julian", "Layla",
    "Oliver", "Samira", "Ethan", "Ananya", "Noah", "Camila", "Jackson", "Leila",
    "Benjamin", "Yusuf", "Henry", "Amara", "Sebastian", "Mei", "Leo", "Tariq"
]

LAST_NAMES = [
    "Rodriguez", "Chen", "Smith", "Patel", "Johnson", "Kim", "Williams", "Garcia",
    "Martinez", "Singh", "Brown", "Davis", "Al-Mansoor", "Taylor", "Anderson", "Thomas",
    "Hernandez", "Moore", "Martin", "Jackson", "Thompson", "White", "Lopez", "Lee",
    "Gonzalez", "Harris", "Clark", "Lewis", "Robinson", "Walker", "Perez", "Hall",
    "Young", "Allen", "Sanchez", "Wright", "King", "Scott", "Green", "Baker"
]

SAMPLE_ISSUES_RAW = [
    {
        "title": "Severe Sinkhole on 5th Avenue",
        "raw_description": "Massive 4-foot deep sinkhole opened up in the middle of 5th Ave and 42nd St. Traffic is completely blocked and cars are swerving into oncoming lanes.",
        "dept_code": DepartmentType.ROADWAYS,
        "severity": IssueSeverity.CRITICAL,
        "status": IssueStatus.ASSIGNED,
        "lat": 40.7527, "lon": -73.9818,
        "address": "5th Ave & 42nd St, New York, NY",
        "confidence": 0.98,
        "reasoning": "Major road collapse blocking traffic and creating imminent danger to motor vehicles and pedestrians.",
    },
    {
        "title": "Burst Water Main Flooding Broadway",
        "raw_description": "Water geyser erupting from street corner on Broadway near Union Square. Water is flooding into subway entrance and nearby storefront basements.",
        "dept_code": DepartmentType.WATER_SEWAGE,
        "severity": IssueSeverity.CRITICAL,
        "status": IssueStatus.ASSIGNED,
        "lat": 40.7359, "lon": -73.9911,
        "address": "Broadway & E 14th St, New York, NY",
        "confidence": 0.99,
        "reasoning": "High-pressure water main rupture with immediate flooding risk to transit and commercial structures.",
    },
    {
        "title": "Sparking Fallen Power Line on Sidewalk",
        "raw_description": "A storm snapped an overhead power line and it's sparking continuously on the wet sidewalk outside the school on 86th St.",
        "dept_code": DepartmentType.ELECTRICAL_LIGHTING,
        "severity": IssueSeverity.CRITICAL,
        "status": IssueStatus.IN_PROGRESS,
        "lat": 40.7788, "lon": -73.9535,
        "address": "E 86th St & 2nd Ave, New York, NY",
        "confidence": 0.97,
        "reasoning": "Live high-voltage electrical wire posing immediate lethal shock hazard near educational institution.",
    },
    {
        "title": "Hazardous Chemical Drum Dumped in Alley",
        "raw_description": "Two rusted 55-gallon drums with toxic warning labels have been abandoned in the alleyway behind commercial buildings, leaking strong-smelling liquid.",
        "dept_code": DepartmentType.SANITATION,
        "severity": IssueSeverity.HIGH,
        "status": IssueStatus.ASSIGNED,
        "lat": 40.7180, "lon": -73.9920,
        "address": "Grand St & Bowery, New York, NY",
        "confidence": 0.94,
        "reasoning": "Illegal hazardous chemical dumping with active fluid leakage into urban environment.",
    },
    {
        "title": "Deep Pothole Causing Flat Tires",
        "raw_description": "Large pothole in the right lane of 8th Ave near 23rd St. Already saw three cars pull over with damaged rims and flat tires.",
        "dept_code": DepartmentType.ROADWAYS,
        "severity": IssueSeverity.HIGH,
        "status": IssueStatus.REPORTED,
        "lat": 40.7445, "lon": -73.9985,
        "address": "8th Ave & W 23rd St, New York, NY",
        "confidence": 0.92,
        "reasoning": "Substantial pavement crater actively causing vehicular mechanical failures.",
    },
    {
        "title": "Clogged Storm Sewer Causing Street Ponding",
        "raw_description": "Storm drain completely blocked with leaves and debris on Canal St. Rainy conditions are causing water to pool 6 inches deep across two lanes.",
        "dept_code": DepartmentType.WATER_SEWAGE,
        "severity": IssueSeverity.HIGH,
        "status": IssueStatus.REPORTED,
        "lat": 40.7195, "lon": -74.0010,
        "address": "Canal St & Broadway, New York, NY",
        "confidence": 0.90,
        "reasoning": "Storm drain blockage resulting in roadway hydroplaning danger.",
    },
    {
        "title": "Traffic Light Dead at Busy Intersection",
        "raw_description": "Traffic lights are completely dark at the 4-way intersection of Houston and Bowery. Drivers are honking and near-miss collisions occurring.",
        "dept_code": DepartmentType.ELECTRICAL_LIGHTING,
        "severity": IssueSeverity.HIGH,
        "status": IssueStatus.ASSIGNED,
        "lat": 40.7245, "lon": -73.9925,
        "address": "E Houston St & Bowery, New York, NY",
        "confidence": 0.96,
        "reasoning": "Unsignaled major intersection creating acute motor vehicle collision risks.",
    },
    {
        "title": "Overflowing Public Dumpster Spilling onto Sidewalk",
        "raw_description": "Commercial dumpster overflowing with garbage bags ripped open by animals. Trash scattered across 30 feet of pedestrian walkway.",
        "dept_code": DepartmentType.SANITATION,
        "severity": IssueSeverity.MEDIUM,
        "status": IssueStatus.REPORTED,
        "lat": 40.7610, "lon": -73.9680,
        "address": "3rd Ave & E 60th St, New York, NY",
        "confidence": 0.88,
        "reasoning": "Municipal sanitation violation causing biohazard and pedestrian sidewalk obstruction.",
    },
    {
        "title": "Cracked Sidewalk Slab Tripping Hazard",
        "raw_description": "Concrete slab on sidewalk lifted by tree roots approximately 3 inches. Several elderly pedestrians have tripped this morning.",
        "dept_code": DepartmentType.ROADWAYS,
        "severity": IssueSeverity.MEDIUM,
        "status": IssueStatus.REPORTED,
        "lat": 40.7905, "lon": -73.9720,
        "address": "Amsterdam Ave & W 96th St, New York, NY",
        "confidence": 0.89,
        "reasoning": "Uneven sidewalk displacement posing repeated pedestrian trip and fall hazard.",
    },
    {
        "title": "Leaking Fire Hydrant Spraying Road",
        "raw_description": "Fire hydrant cap is loose and spraying a steady stream of clean water across the bike lane into traffic.",
        "dept_code": DepartmentType.WATER_SEWAGE,
        "severity": IssueSeverity.MEDIUM,
        "status": IssueStatus.RESOLVED,
        "lat": 40.7310, "lon": -73.9850,
        "address": "2nd Ave & E 10th St, New York, NY",
        "confidence": 0.91,
        "reasoning": "Municipal water wastage and minor cycling lane obstruction.",
    },
    {
        "title": "Flickering Street Lamp on Residential Block",
        "raw_description": "Street lamp outside #342 has been strobing on and off all night for the past three days.",
        "dept_code": DepartmentType.ELECTRICAL_LIGHTING,
        "severity": IssueSeverity.LOW,
        "status": IssueStatus.REPORTED,
        "lat": 40.7410, "lon": -74.0040,
        "address": "W 19th St & 9th Ave, New York, NY",
        "confidence": 0.93,
        "reasoning": "Non-critical lighting fixture malfunction with minimal immediate safety risk.",
    },
    {
        "title": "Graffiti on Public Park Benches",
        "raw_description": "Spray paint tagging on three newly installed wooden benches inside Washington Square Park.",
        "dept_code": DepartmentType.SANITATION,
        "severity": IssueSeverity.LOW,
        "status": IssueStatus.RESOLVED,
        "lat": 40.7308, "lon": -73.9973,
        "address": "Washington Square Park, New York, NY",
        "confidence": 0.95,
        "reasoning": "Cosmetic property vandalism without structural or health hazards.",
    },
]


def random_coord(lat_min=LAT_MIN, lat_max=LAT_MAX, lon_min=LON_MIN, lon_max=LON_MAX):
    """Generate a random coordinate within the city bounding box."""
    lat = round(random.uniform(lat_min, lat_max), 6)
    lon = round(random.uniform(lon_min, lon_max), 6)
    return lat, lon


def create_point_wkt(lon: float, lat: float) -> WKTElement:
    """Create a GeoAlchemy2 WKTElement Point with SRID 4326."""
    return WKTElement(f"SRID=4326;POINT({lon:.6f} {lat:.6f})", srid=4326)


async def seed_database(clean: bool = False) -> Dict[str, int]:
    """Seed the database with departments, workers, issues, and logs."""
    async with AsyncSessionLocal() as session:
        if clean:
            print("Cleaning existing database records...")
            await session.execute(delete(DispatchLog))
            await session.execute(delete(Issue))
            await session.execute(delete(Worker))
            await session.execute(delete(Department))
            await session.commit()
            print("Existing records cleared.")

        # 1. Seed or retrieve Departments
        departments_map: Dict[DepartmentType, Department] = {}
        for dept_data in DEPARTMENTS_DATA:
            res = await session.execute(
                select(Department).where(Department.code == dept_data["code"])
            )
            existing_dept = res.scalar_one_or_none()
            if existing_dept:
                departments_map[dept_data["code"]] = existing_dept
            else:
                dept = Department(
                    name=dept_data["name"],
                    code=dept_data["code"],
                    description=dept_data["description"],
                )
                session.add(dept)
                departments_map[dept_data["code"]] = dept

        await session.flush()

        # 2. Seed Workers (10 workers per department = 40 total)
        res_workers = await session.execute(select(Worker))
        existing_workers_count = len(res_workers.scalars().all())
        
        workers_created = 0
        all_workers: List[Worker] = []

        if existing_workers_count == 0:
            print("Seeding 40 field workers across departments with PostGIS coordinates...")
            used_names = set()
            worker_id_counter = 1

            for dept_code, dept_obj in departments_map.items():
                for i in range(10):
                    while True:
                        fn = random.choice(FIRST_NAMES)
                        ln = random.choice(LAST_NAMES)
                        full_name = f"{fn} {ln}"
                        if full_name not in used_names:
                            used_names.add(full_name)
                            break

                    lat, lon = random_coord()
                    # 70% available, 15% dispatched, 10% on_site, 5% offline
                    status_choice = random.choices(
                        [
                            WorkerStatus.AVAILABLE,
                            WorkerStatus.DISPATCHED,
                            WorkerStatus.ON_SITE,
                            WorkerStatus.OFFLINE,
                        ],
                        weights=[0.70, 0.15, 0.10, 0.05],
                        k=1,
                    )[0]

                    worker = Worker(
                        name=full_name,
                        phone=f"+1-212-555-{1000 + worker_id_counter:04d}",
                        department_id=dept_obj.id,
                        status=status_choice,
                        location=create_point_wkt(lon, lat),
                    )
                    session.add(worker)
                    all_workers.append(worker)
                    worker_id_counter += 1
                    workers_created += 1

            await session.flush()
        else:
            res_all = await session.execute(select(Worker))
            all_workers = list(res_all.scalars().all())

        # 3. Seed Issues and Dispatch Logs
        res_issues = await session.execute(select(Issue))
        existing_issues_count = len(res_issues.scalars().all())
        issues_created = 0
        logs_created = 0

        if existing_issues_count == 0:
            print("Seeding realistic civic issues and dispatch logs...")
            now = datetime.now(timezone.utc)

            for i, issue_data in enumerate(SAMPLE_ISSUES_RAW, start=1):
                dept_obj = departments_map.get(issue_data["dept_code"])
                dept_id = dept_obj.id if dept_obj else None

                assigned_worker_id = None
                assigned_at = None
                resolved_at = None

                # If issue is assigned, in_progress, or resolved, pick a worker from the same department
                if issue_data["status"] in (IssueStatus.ASSIGNED, IssueStatus.IN_PROGRESS, IssueStatus.RESOLVED):
                    dept_workers = [w for w in all_workers if w.department_id == dept_id]
                    if dept_workers:
                        assigned_worker = random.choice(dept_workers)
                        assigned_worker_id = assigned_worker.id
                        assigned_at = now - timedelta(minutes=random.randint(15, 120))
                        if issue_data["status"] == IssueStatus.RESOLVED:
                            resolved_at = now - timedelta(minutes=random.randint(2, 10))

                ticket_num = f"CIVIC-{now.year}-{1000 + i:04d}"
                issue = Issue(
                    ticket_number=ticket_num,
                    title=issue_data["title"],
                    raw_description=issue_data["raw_description"],
                    department_id=dept_id,
                    severity=issue_data["severity"],
                    status=issue_data["status"],
                    location=create_point_wkt(issue_data["lon"], issue_data["lat"]),
                    address_text=issue_data["address"],
                    citizen_contact=f"citizen{i}@example.com",
                    assigned_worker_id=assigned_worker_id,
                    assigned_at=assigned_at,
                    resolved_at=resolved_at,
                    triage_confidence=issue_data["confidence"],
                    triage_reasoning=issue_data["reasoning"],
                    created_at=now - timedelta(minutes=random.randint(120, 600)),
                )
                session.add(issue)
                await session.flush()
                issues_created += 1

                # Create dispatch log if assigned
                if assigned_worker_id:
                    distance_km = round(random.uniform(0.4, 4.5), 2)
                    priority_score = round(random.uniform(65.0, 98.0), 1)
                    log = DispatchLog(
                        issue_id=issue.id,
                        worker_id=assigned_worker_id,
                        calculated_distance_km=distance_km,
                        priority_score=priority_score,
                        dispatched_at=assigned_at or now,
                        notes=f"Automated dispatch to nearest qualified unit ({distance_km} km away)",
                    )
                    session.add(log)
                    logs_created += 1

            await session.commit()

        stats = {
            "departments": len(departments_map),
            "workers_created": workers_created,
            "issues_created": issues_created,
            "logs_created": logs_created,
        }
        print(f"Seeding completed successfully: {stats}")
        return stats


def main():
    parser = argparse.ArgumentParser(description="Seed Civic Spatial Routing Database")
    parser.add_argument(
        "--clean",
        action="store_true",
        help="Wipe existing records before seeding new data",
    )
    args = parser.parse_args()
    asyncio.run(seed_database(clean=args.clean))


if __name__ == "__main__":
    main()
