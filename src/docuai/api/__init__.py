"""FastAPI REST layer. Serve with ``uvicorn docuai.api.app:create_app --factory``."""

from docuai.api.app import create_app, run

__all__ = ["create_app", "run"]
