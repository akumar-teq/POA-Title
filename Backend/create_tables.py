"""
Convenience script — creates all DB tables from SQLAlchemy models.
Safe to run multiple times (uses checkfirst=True).

Usage:
    cd Backend
    source venv/bin/activate
    python create_tables.py
"""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))

from app.core.database import Base, sync_engine
import app.models  # noqa — registers all models

if __name__ == "__main__":
    print("Creating tables...")
    Base.metadata.create_all(bind=sync_engine, checkfirst=True)
    tables = sorted(Base.metadata.tables.keys())
    print(f"Done. Tables: {', '.join(tables)}")
