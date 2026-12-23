"""Vercel serverless entry point.

Vercel looks for a callable named `app` or `handler` in api/index.py.
We import the FastAPI app and re-export it so the @vercel/python runtime
can wrap it as an ASGI handler.
"""

import sys
from pathlib import Path

# Make the project root importable (api/ is one level below the root)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app  # noqa: E402  (import after sys.path change)

__all__ = ["app"]
