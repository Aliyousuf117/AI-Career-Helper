"""Vercel serverless entry point.

Vercel looks for a callable named `app` or `handler` in api/index.py.
We import the FastAPI app and re-export it so the @vercel/python runtime
can wrap it as an ASGI handler.
"""

import os
import sys
from pathlib import Path

# The live site's settings that aren't secret (keys and DATABASE_URL are project variables on
# Vercel, and win over these). They are here and not in vercel.json because its `env` block is
# lost when a deployment is repeated with Vercel's "Redeploy".
LIVE_SETTINGS = {
    "APP_ENV": "production",
    "AUTO_CREATE_TABLES": "false",
    "AUTO_MIGRATE": "true",
    "DB_POOL": "false",
    "SCHEDULER_ENABLED": "false",
    "REGISTRATION_ENABLED": "false",
    "UPLOAD_STORAGE": "database",
    "UPLOAD_DIR": "/tmp/uploads",
    "MAX_UPLOAD_MB": "4",
}
for name, value in LIVE_SETTINGS.items():
    os.environ.setdefault(name, value)

# Make the project root importable (api/ is one level below the root)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.main import app  # noqa: E402  (import after the settings and sys.path)

__all__ = ["app"]
