from fastapi import APIRouter

from app.api.v1 import (
    architecture,
    audits,
    auth,
    frontend_audits,
    github,
    ingestion,
    intelligence,
    knowledge,
    patches,
    projects,
    repository_chat,
    simulations,
    system,
    tasks,
    verifications,
)

api_v1_router = APIRouter()
api_v1_router.include_router(system.router)
api_v1_router.include_router(auth.router)
api_v1_router.include_router(projects.router)
api_v1_router.include_router(tasks.router)
api_v1_router.include_router(ingestion.router)
api_v1_router.include_router(intelligence.router)
api_v1_router.include_router(knowledge.router)
api_v1_router.include_router(audits.router)
api_v1_router.include_router(patches.router)
api_v1_router.include_router(verifications.router)
api_v1_router.include_router(simulations.router)
api_v1_router.include_router(frontend_audits.router)
api_v1_router.include_router(architecture.router)
api_v1_router.include_router(repository_chat.router)
api_v1_router.include_router(github.router)
