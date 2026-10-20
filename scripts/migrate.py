import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def main():
    os.chdir(str(PROJECT_ROOT))

    args = sys.argv[1:]
    if not args:
        args = ["--help"]

    result = subprocess.run(["alembic"] + args, shell=True)
    sys.exit(result.returncode)


if __name__ == "__main__":
    main()
