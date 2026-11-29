"""Vercel FastAPI entry point. The local Streamlit UI remains available separately."""

from forgeai.api import app

__all__ = ["app"]
