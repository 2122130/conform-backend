"""Waitlist-only API — LP 公開用（動画処理なし・軽量デプロイ向け）"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routers import waitlist

app = FastAPI(
    title="Conform Waitlist API",
    description="LP ウェイトリスト登録 API",
    version="0.1.0",
)

origins = [o.strip() for o in settings.cors_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(waitlist.router)


@app.get("/health")
def health():
    return {"status": "ok", "service": "waitlist"}
