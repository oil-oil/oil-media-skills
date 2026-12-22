"""Shared, working-directory-independent data path policy."""

import os
from pathlib import Path


def resolve_data_dir(explicit: Path | None) -> Path:
    if explicit is not None:
        return explicit.expanduser().resolve()
    home = os.environ.get("OIL_CONTENT_PLAN_HOME")
    return (Path(home).expanduser() if home else Path.home() / ".oil-content-plan").resolve()


def data_source(explicit: Path | None) -> str:
    if explicit is not None:
        return "--data-dir"
    return "OIL_CONTENT_PLAN_HOME" if os.environ.get("OIL_CONTENT_PLAN_HOME") else "默认主目录"
