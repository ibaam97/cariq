# Stub router for Q&A chat endpoints. Implement in a feature branch.

from fastapi import APIRouter

router = APIRouter(prefix="/chat", tags=["chat"])

# TODO: POST /chat/messages    — send a message; AI responds with car context injected
# TODO: GET  /chat/messages    — list conversation history for a car
# TODO: DELETE /chat/messages  — clear conversation history
