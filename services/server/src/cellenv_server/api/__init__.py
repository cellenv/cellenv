from fastapi import APIRouter

from .routes import agent, audit, health, inventory, jobs, policies, templates

api_router = APIRouter(prefix="/api/v1")
for module in (health, templates, jobs, audit, policies, inventory):
    api_router.include_router(module.router)

agent_router = agent.router
