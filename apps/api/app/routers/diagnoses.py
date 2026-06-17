# Stub router for AI diagnosis endpoints. Implement in a feature branch.

from fastapi import APIRouter

router = APIRouter(prefix="/diagnoses", tags=["diagnoses"])

# TODO: POST /diagnoses                     — submit fault codes / symptoms / media → AI diagnosis
# TODO: GET  /diagnoses                     — list user's past diagnoses
# TODO: GET  /diagnoses/{diagnosis_id}      — get single diagnosis result
# TODO: DELETE /diagnoses/{diagnosis_id}    — delete diagnosis + cascade R2 media
