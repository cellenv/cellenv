from fastapi import APIRouter

from .routes import audit, devices, health, jobs, policy, templates

api_router = APIRouter(prefix="/api/v1")
for module in (health, templates, jobs, audit, policy, devices):
    api_router.include_router(module.router)
