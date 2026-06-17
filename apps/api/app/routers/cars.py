# Stub router for car management endpoints. Implement in a feature branch.

from fastapi import APIRouter

router = APIRouter(prefix="/cars", tags=["cars"])

# TODO: GET    /cars           — list user's cars
# TODO: POST   /cars           — add a car (DVLA lookup + manual fallback)
# TODO: GET    /cars/{car_id}  — get single car
# TODO: PATCH  /cars/{car_id}  — update car details
# TODO: DELETE /cars/{car_id}  — delete car (cascades in DB)
