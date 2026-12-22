"""Start the local prototype: python run.py"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402

from app import create_app  # noqa: E402
from app.db import db  # noqa: E402
from app.models import User  # noqa: E402

app = create_app()

with app.app_context():
    if not db.scalar(select(User).limit(1)):
        from scripts.seed_demo import seed
        seed(app)

if __name__ == "__main__":
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", "5000")),
        debug=False,
        use_reloader=False,
    )
