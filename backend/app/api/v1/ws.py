"""WebSocket endpoint for realtime presence.

Clients authenticate with ``/api/v1/ws?token=<access token>``. There is no
server-push relay: the socket only confirms the authenticated account and
answers ping frames with pong frames. Clients learn about updates by polling
the REST notification/request endpoints; the outbox worker has no Redis/WS
bridge. An invalid, expired or revoked token is closed with code 4401.
"""


import asyncio
import json
import logging

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from sqlalchemy import select

from app.core.security import get_token_verifier
from app.core.time import utcnow
from app.db.session import get_session_factory
from app.models.account import Account
from app.models.enums import AccountStatus

logger = logging.getLogger(__name__)
router = APIRouter(tags=["realtime"])


def _authorise_socket(token: str | None) -> str | None:
    if not token:
        return None
    try:
        claims = get_token_verifier().verify(token)
    except Exception:
        return None
    db = get_session_factory()()
    try:
        account = db.scalar(select(Account).where(Account.auth_subject == claims.uid))
        if account is None or account.status not in (AccountStatus.ACTIVE, AccountStatus.PENDING_DELETION):
            return None
        if account.tokens_valid_after is not None and claims.auth_time < account.tokens_valid_after:
            return None
        return str(account.id)
    finally:
        db.close()


@router.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket, token: str | None = Query(default=None)) -> None:
    account_id = await asyncio.to_thread(_authorise_socket, token)
    if account_id is None:
        await websocket.close(code=4401)
        return
    await websocket.accept()
    await websocket.send_json(
        {"type": "connected", "account_id": account_id, "server_time": utcnow().isoformat()}
    )
    try:
        while True:
            raw = await websocket.receive_text()
            kind = None
            try:
                data = json.loads(raw)
                if isinstance(data, dict):
                    kind = data.get("type")
            except ValueError:
                kind = raw.strip().lower()
            if kind == "ping":
                await websocket.send_json({"type": "pong", "server_time": utcnow().isoformat()})
    except WebSocketDisconnect:
        pass
