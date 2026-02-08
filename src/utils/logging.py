"""
统一 logger，根据 config 的 environment 设置级别与格式。
"""
import logging
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from src.core.config import Settings


def setup_logging(environment: str = "dev") -> None:
    level = logging.DEBUG if environment == "dev" else logging.INFO
    format_str = (
        "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"
        if environment == "dev"
        else "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
    )
    logging.basicConfig(
        level=level,
        format=format_str,
        datefmt="%Y-%m-%d %H:%M:%S",
        stream=sys.stdout,
        force=True,
    )


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
