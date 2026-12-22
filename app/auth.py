"""Login/register/logout and role guards."""
from __future__ import annotations

from functools import wraps
from urllib.parse import urlsplit

from flask import Blueprint, abort, flash, g, redirect, render_template, request, session, url_for
from sqlalchemy import select
from werkzeug.security import check_password_hash, generate_password_hash

from .db import db
from .models import User

bp = Blueprint("auth", __name__)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            flash("请先登录。", "warning")
            return redirect(url_for("auth.login", next=request.path))
        return view(*args, **kwargs)
    return wrapped


def admin_required(view):
    @login_required
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not g.user.is_admin:
            abort(403)
        return view(*args, **kwargs)
    return wrapped


def user_required(view):
    """Ordinary-user pages are closed to administrators; they go to their own console."""
    @login_required
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user.is_admin:
            return redirect(url_for("admin.dashboard"))
        return view(*args, **kwargs)
    return wrapped


def _landing_url(user) -> str:
    return url_for("admin.dashboard") if user.is_admin else url_for("user.dashboard")


def _safe_next(target: str | None) -> str | None:
    if not target:
        return None
    parsed = urlsplit(target)
    if parsed.scheme or parsed.netloc or not target.startswith("/"):
        return None
    return target


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user is not None:
        return redirect(_landing_url(g.user))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = db.scalar(select(User).where(User.username == username))
        if user and check_password_hash(user.password_hash, password):
            session.clear()
            session["user_id"] = user.id
            flash(f"欢迎回来，{user.username}。", "success")
            nxt = _safe_next(request.args.get("next"))
            if user.is_admin:
                if not nxt or not nxt.startswith("/admin"):
                    nxt = url_for("admin.dashboard")
                return redirect(nxt)
            return redirect(nxt or url_for("user.dashboard"))
        flash("用户名或密码错误。", "danger")
    return render_template("login.html")


@bp.route("/register", methods=["GET", "POST"])
def register():
    if g.user is not None:
        return redirect(_landing_url(g.user))
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        password2 = request.form.get("password2", "")
        if not (3 <= len(username) <= 30):
            flash("用户名长度应为 3–30 个字符。", "danger")
        elif len(password) < 6:
            flash("密码至少 6 位。", "danger")
        elif password != password2:
            flash("两次输入的密码不一致。", "danger")
        elif db.scalar(select(User).where(User.username == username)):
            flash("用户名已存在。", "danger")
        else:
            user = User(username=username, password_hash=generate_password_hash(password), is_admin=False)
            db.add(user)
            db.commit()
            flash("注册成功，请登录。", "success")
            return redirect(url_for("auth.login"))
    return render_template("register.html")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("已退出登录。", "info")
    return redirect(url_for("auth.login"))
