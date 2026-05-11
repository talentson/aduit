from pathlib import Path

MARKERS = ["PROJECT.md", ".git"]

def locate_project_root(start: Path | None = None, max_steps: int = 10) -> Path:
    if start is None:
        start = Path(__file__).resolve()
    p = start
    for _ in range(max_steps):
        if any((p / marker).exists() for marker in MARKERS):
            return p
        if p == p.parent:
            break
        p = p.parent
    # Fallback: climb a few levels up from the file location
    try:
        return Path(__file__).resolve().parents[3]
    except Exception:
        return start.parent
