"""
Celery worker entrypoint.

Usage:
    cd Backend
    source venv/bin/activate
    python worker.py
"""
from app.workers.celery_app import celery_app

if __name__ == "__main__":
    celery_app.worker_main(["worker", "--loglevel=info"])
