"""Vercel serverless entry point.

The Docker/uvicorn path is unchanged. This file only adapts the same FastAPI
app to Vercel's Python runtime, so both deployments run identical code.
"""

from mangum import Mangum

from backend.main import app

# Lifespan events are not needed here and can be noisy in a serverless runtime.
handler = Mangum(app, lifespan="off")
