from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IGNORE_DIRS = {
    ".git",
    ".venv",
    ".mypy_cache",
    ".pytest_cache",
    "__pycache__",
    ".ruff_cache",
}


def iter_python_files(base: Path) -> list[Path]:
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in IGNORE_DIRS]
        for filename in filenames:
            if filename.endswith(".py"):
                yield Path(dirpath) / filename


def snapshot() -> dict[str, float]:
    files = {}
    for path in iter_python_files(ROOT):
        try:
            files[str(path.relative_to(ROOT))] = path.stat().st_mtime_ns
        except FileNotFoundError:
            continue
    return files


def run_mypy() -> None:
    print(f"\n[{time.strftime('%H:%M:%S')}] Running mypy...")
    result = subprocess.run(
        ["uv", "run", "mypy", "."],
        cwd=str(ROOT),
        text=True,
    )
    if result.returncode == 0:
        print(f"[{time.strftime('%H:%M:%S')}] mypy passed.")
    else:
        print(f"[{time.strftime('%H:%M:%S')}] mypy reported issues.")


def main() -> None:
    state = snapshot()
    print(f"Watching {ROOT} for Python changes. Press Ctrl+C to stop.")
    run_mypy()
    try:
        while True:
            time.sleep(1.0)
            current = snapshot()
            if current != state:
                state = current
                run_mypy()
    except KeyboardInterrupt:
        print("\nStopping mypy watcher.")


if __name__ == "__main__":
    main()
