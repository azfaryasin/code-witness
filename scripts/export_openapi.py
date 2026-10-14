"""Export the actual FastAPI contracts without connecting to FalkorDB."""

import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / "backend"))
from app.api.main import create_app  # noqa: E402

(root / "frontend" / "openapi.json").write_text(json.dumps(create_app().openapi(), indent=2) + "\n")
