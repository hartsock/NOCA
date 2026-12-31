import logging
import os


def _build_logger() -> logging.Logger:
    level_name = os.environ.get("NOCA_LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    return logging.getLogger("newt_harness")


logger = _build_logger()
