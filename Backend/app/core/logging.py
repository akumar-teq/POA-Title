import sys
import os
from loguru import logger
from app.core.config import get_settings

settings = get_settings()


def setup_logging() -> None:
    logger.remove()
    os.makedirs(settings.log_dir, exist_ok=True)

    fmt = (
        "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{line}</cyan> — <level>{message}</level>"
    )

    logger.add(sys.stdout, format=fmt, level=settings.log_level, colorize=True)

    logger.add(
        f"{settings.log_dir}/app_{{time:YYYY-MM-DD}}.log",
        rotation="00:00",
        retention="14 days",
        compression="zip",
        level="INFO",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{line} — {message}",
        serialize=False,
    )

    logger.add(
        f"{settings.log_dir}/error_{{time:YYYY-MM-DD}}.log",
        rotation="00:00",
        retention="30 days",
        compression="zip",
        level="ERROR",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{line} — {message}\n{exception}",
    )

    logger.info(f"{settings.app_name} v{settings.app_version} | env={settings.app_env} | logging ready")
