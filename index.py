"""Vercel entrypoint: Vercel finds the Flask instance named `app` in this file."""
from app import create_app

app = create_app()
