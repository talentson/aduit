#!/usr/bin/env python3
import os
import shutil
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
LEGACY_DIR = BASE / 'legacy_prefixed_cleanup'
LEGACY_DIR.mkdir(parents=True, exist_ok=True)

PREFIXES = ('enhanced_', 'unified_', 'optimized_')

def dry_run_move(src_path: Path, dst_dir: Path) -> bool:
    try:
        if not src_path.exists():
            return False
        dst = dst_dir / src_path.name
        print(f"Would move: {src_path} -> {dst}")
        return True
    except Exception:
        return False

def main(dry_run: bool = True, commit: bool = False, wipe: bool = False):
    for root, dirs, files in os.walk(BASE):
        for f in files:
            if any(f.startswith(p) for p in PREFIXES):
                src = Path(root) / f
                if dry_run:
                    dry_run_move(src, LEGACY_DIR)
                elif wipe:
                    # Hard delete to permanently remove legacy files
                    try:
                        os.remove(str(src))
                        print(f"Deleted: {src}")
                    except Exception as e:
                        print(f"Failed to delete {src}: {e}")
                else:
                    dst = LEGACY_DIR / f
                    try:
                        shutil.move(str(src), str(dst))
                        print(f"Moved: {src} -> {dst}")
                    except Exception as e:
                        print(f"Failed to move {src} -> {dst}: {e}")

if __name__ == '__main__':
    # Optional: run with --commit to actually move files, --wipe to delete instead
    import sys
    commit = False
    wipe = False
    if len(sys.argv) > 1:
        if "--commit" in sys.argv:
            commit = True
        if "--wipe" in sys.argv:
            wipe = True
    main(dry_run=not commit, commit=commit, wipe=wipe)
