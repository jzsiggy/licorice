from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import api_router
from app.core.config import settings

app = FastAPI(title="licorice.ai", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    # The app authenticates with bearer tokens (not cookies), so credentials are
    # off — which keeps the wildcard header/method lists valid. The exact prod
    # frontend origin is allowed, plus Vercel preview deployments by regex.
    allow_origins=[settings.frontend_origin],
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["health"])
def health():
    return {"status": "ok", "env": settings.env}


app.include_router(api_router, prefix="/api")
