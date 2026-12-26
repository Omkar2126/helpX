"""Aggregates all version-1 routers."""


from fastapi import APIRouter

from app.api.v1 import (
    admin,
    ai,
    auth,
    notifications,
    requests,
    rewards,
    safety,
    sos,
    storage_local,
    taxonomy,
    verifications,
    volunteer,
    ws,
)

api_router = APIRouter()

api_router.include_router(auth.router)
api_router.include_router(taxonomy.router)
api_router.include_router(ai.router)
api_router.include_router(verifications.router)
api_router.include_router(verifications.qualifications_router)
api_router.include_router(requests.router)
api_router.include_router(volunteer.router)
api_router.include_router(rewards.router)
api_router.include_router(sos.router)
api_router.include_router(sos.volunteer_router)
api_router.include_router(safety.router)
api_router.include_router(safety.contacts_router)
api_router.include_router(notifications.router)
api_router.include_router(notifications.devices_router)
api_router.include_router(admin.router)
api_router.include_router(storage_local.router)
api_router.include_router(ws.router)
