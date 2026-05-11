from backend.config.loader import load_config
from backend.logging.logging_config import setup_logging
CONFIG = None

def bootstrap():
    cfg = load_config()
    # Initialize logging early using configured log directory
    try:
        setup_logging(__name__, cfg.LOG_DIR)
    except Exception:
        # Best-effort logging init; the rest of startup should still proceed
        pass
    # Expose global config for runtime access
    global CONFIG
    CONFIG = cfg
    return cfg
