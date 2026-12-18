"""CLI runner for launching the backend server with a Windows-safe event loop."""

from __future__ import annotations

import os
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any, cast

from uvicorn.main import main as uvicorn_cli

from app.core.logging import configure_runtime_logging

_DEFAULT_APP_TARGET = "app.main:app"
_WINDOWS_LOOP_FACTORY = "app.main:create_event_loop"


def build_uvicorn_args(
    argv: Sequence[str],
    *,
    platform: str = sys.platform,
    backend_dir: str | None = None,
    cwd: Path | None = None,
) -> list[str]:
    """Build Uvicorn CLI arguments with Windows selector-loop and app-dir defaults."""

    args = list(argv)
    if "--help" in args or "-h" in args or "--version" in args:
        return args

    has_loop_flag = any(arg == "--loop" or arg.startswith("--loop=") for arg in args)
    if platform == "win32" and not has_loop_flag:
        args.extend(["--loop", _WINDOWS_LOOP_FACTORY])

    if backend_dir is not None:
        has_app_dir = any(arg == "--app-dir" or arg.startswith("--app-dir=") for arg in args)
        current_dir = (cwd or Path.cwd()).resolve()
        if not has_app_dir and current_dir != Path(backend_dir).resolve():
            args.extend(["--app-dir", backend_dir])

    return args


def run_server(argv: Sequence[str] | None = None) -> int:
    """Start Uvicorn for the backend application."""

    backend_dir = str(Path(__file__).resolve().parents[1])
    if backend_dir not in sys.path:
        sys.path.insert(0, backend_dir)

    os.environ.setdefault("UVICORN_APP", _DEFAULT_APP_TARGET)
    raw_argv = list(sys.argv[1:] if argv is None else argv)
    if not any(flag in raw_argv for flag in ("--help", "-h", "--version")):
        configure_runtime_logging()
    args = build_uvicorn_args(
        raw_argv,
        backend_dir=backend_dir,
    )
    cli = cast(Any, uvicorn_cli)
    result = cli.main(args=args, prog_name="python -m app", standalone_mode=True)
    return int(result) if isinstance(result, int) else 0


if __name__ == "__main__":
    raise SystemExit(run_server())
