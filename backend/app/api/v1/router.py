from fastapi import APIRouter

from app.api.v1.admin import admin_router, trust_router
from app.api.v1.auth import router as auth_router
from app.api.v1.collaboration import router as collaboration_router
from app.api.v1.documents import documents_router, verifications_router
from app.api.v1.experts import router as experts_router
from app.api.v1.health import router as health_router
from app.api.v1.marketplace import requirements_router, services_router
from app.api.v1.organizations import router as organizations_router
from app.api.v1.taxonomy import router as taxonomy_router

api_v1_router = APIRouter()
api_v1_router.include_router(health_router)
api_v1_router.include_router(auth_router)
api_v1_router.include_router(taxonomy_router)
api_v1_router.include_router(experts_router)
api_v1_router.include_router(services_router)
api_v1_router.include_router(organizations_router)
api_v1_router.include_router(requirements_router)
api_v1_router.include_router(collaboration_router)
api_v1_router.include_router(documents_router)
api_v1_router.include_router(verifications_router)
api_v1_router.include_router(trust_router)
api_v1_router.include_router(admin_router)
