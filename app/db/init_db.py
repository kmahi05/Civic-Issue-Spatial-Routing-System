import asyncio
from sqlalchemy import text
from app.db.session import engine
from app.models.base import Base
# Import all models to ensure they are registered with Base.metadata
import app.models  # noqa: F401


async def init_db() -> None:
    """Initialize database tables and PostGIS extension."""
    print("Connecting to database and initializing spatial tables...")
    async with engine.begin() as conn:
        # Enable PostGIS extension
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS postgis;"))
        # Create all tables registered with SQLAlchemy Base metadata
        await conn.run_sync(Base.metadata.create_all)
    print("Database schema successfully initialized.")


if __name__ == "__main__":
    asyncio.run(init_db())
