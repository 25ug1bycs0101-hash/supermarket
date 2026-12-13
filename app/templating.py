"""Shared Jinja2 templating setup and subfolder-safe relative URL helpers."""

from pathlib import Path

from fastapi import Request
from fastapi.templating import Jinja2Templates

BASE_DIR = Path(__file__).resolve().parent.parent
FRONTEND_DIR = BASE_DIR / "frontend"


def get_base_prefix(request: Request) -> str:
    """Return relative path prefix ('', '../', '../../') from route depth.

    Avoids root-relative leading '/' URLs in HTML/CSS/redirects so the app
    works identically at http://localhost:8000 and when hosted under a subfolder.
    """
    route = request.scope.get("route")
    route_path = getattr(route, "path", None)
    if not route_path:
        raw_path = request.url.path
        root_path = request.scope.get("root_path", "").rstrip("/")
        if root_path and raw_path.startswith(root_path):
            raw_path = raw_path[len(root_path) :] or "/"
        route_path = raw_path

    segments = [seg for seg in route_path.split("/") if seg]
    depth = max(0, len(segments) - 1)
    return "../" * depth


def _inject_base_prefix(request: Request) -> dict[str, str]:
    """Context processor adding base_prefix to every rendered Jinja2 template."""
    return {"base_prefix": get_base_prefix(request)}


templates = Jinja2Templates(
    directory=str(FRONTEND_DIR / "templates"),
    context_processors=[_inject_base_prefix],
)
