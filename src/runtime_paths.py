"""One external data/config root for source and frozen Windows builds."""

from pathlib import Path
import sys


def project_root():
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[1]


PROJECT_ROOT = project_root()
