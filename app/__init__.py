"""Flask application factory for the diabetes-screening teaching prototype."""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from flask import Flask, g, render_template, session

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv_file() -> None:
    """Tiny .env loader (KEY=VALUE), enough for a local thesis project."""
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def create_app(test_config: dict | None = None) -> Flask:
    _load_dotenv_file()
    app = Flask(__name__, instance_relative_config=True)
    instance = Path(app.instance_path)
    instance.mkdir(parents=True, exist_ok=True)
    db_path = instance / os.environ.get("DIABETES_DB", "diabetes.db")
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "local-dev-secret-change-before-deploy"),
        DATABASE_URL=os.environ.get("DATABASE_URL", "sqlite:///" + db_path.as_posix()),
        MAX_CONTENT_LENGTH=2 * 1024 * 1024,
        APP_TITLE="糖筛助手 · 基于RAG的糖尿病辅助筛查",
        LLM_ENABLED=os.environ.get("LLM_ENABLED", "0") == "1",
    )
    if test_config:
        app.config.update(test_config)

    from .db import init_db
    init_db(app)

    from .auth import bp as auth_bp
    from .user import bp as user_bp
    from .admin import bp as admin_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(user_bp)
    app.register_blueprint(admin_bp)

    @app.before_request
    def load_logged_in_user():
        user_id = session.get("user_id")
        g.user = None
        if user_id is not None:
            from .db import db
            from .models import User
            g.user = db.get(User, user_id)

    @app.context_processor
    def inject_globals():
        return {
            "current_user": getattr(g, "user", None),
            "now": datetime.now(),
            "app_title": app.config["APP_TITLE"],
        }

    @app.template_filter("datefmt")
    def datefmt(value, fmt="%Y-%m-%d %H:%M"):
        return value.strftime(fmt) if value else "—"

    @app.errorhandler(404)
    def not_found(error):  # noqa: ANN001
        return render_template("error.html", code=404, message="页面不存在"), 404

    @app.errorhandler(403)
    def forbidden(error):  # noqa: ANN001
        return render_template("error.html", code=403, message="需要管理员权限"), 403

    @app.errorhandler(413)
    def too_large(error):  # noqa: ANN001
        return render_template("error.html", code=413, message="上传文件超过 2MB 限制"), 413

    return app
