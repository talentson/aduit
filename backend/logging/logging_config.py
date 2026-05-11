import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

def ensure_log_dir(path: str) -> None:
    p = Path(path)
    if not p.exists():
        p.mkdir(parents=True, exist_ok=True)

def setup_logging(name: str = __name__, log_dir: str = "logs"):
    ensure_log_dir(log_dir)
    logger = logging.getLogger(name)
    logger.setLevel(logging.INFO)

    # Console handler
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
    ch.setFormatter(fmt)
    if not any(isinstance(h, logging.StreamHandler) for h in logger.handlers):
        logger.addHandler(ch)

    # Rotating file handler
    log_file = Path(log_dir) / f"{name}.log"
    rf = RotatingFileHandler(str(log_file), maxBytes=5 * 1024 * 1024, backupCount=3)
    rf.setFormatter(fmt)
    if not any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        logger.addHandler(rf)

    return logger
