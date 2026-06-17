# Stub router for maintenance reminder endpoints. Implement in a feature branch.

from fastapi import APIRouter

router = APIRouter(prefix="/reminders", tags=["reminders"])

# TODO: GET    /reminders                — list user's reminders
# TODO: POST   /reminders                — create a reminder
# TODO: PATCH  /reminders/{reminder_id}  — update a reminder
# TODO: DELETE /reminders/{reminder_id}  — delete a reminder
# TODO: POST   /reminders/{reminder_id}/done — mark reminder complete
