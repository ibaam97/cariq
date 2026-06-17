# Stub router for garage finder endpoints. Implement in a feature branch.

from fastapi import APIRouter

router = APIRouter(prefix="/garages", tags=["garages"])

# TODO: GET /garages/nearby — search nearby garages via Google Places (cached by grid square)
# TODO: GET /garages/{place_id} — get garage details
