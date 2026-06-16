from fastapi import APIRouter
from app.api.v1.endpoints import webhook, health, inbound_email, admin, cms, auth

api_router = APIRouter()

api_router.include_router(health.router,        prefix="/health",  tags=["Health"])
api_router.include_router(webhook.router,       prefix="/webhook", tags=["Webhook"])
api_router.include_router(inbound_email.router, prefix="/email",   tags=["Inbound Email"])
api_router.include_router(auth.router,          prefix="/auth",    tags=["Auth"])
api_router.include_router(admin.router,         prefix="/admin",   tags=["Admin"])
api_router.include_router(cms.router,           prefix="/cms",     tags=["CMS"])
