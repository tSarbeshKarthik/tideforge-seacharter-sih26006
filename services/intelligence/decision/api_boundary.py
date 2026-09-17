"""Bound transport size/concurrency before parsing; auth at the service boundary.

Public deployment still requires an authenticated reverse proxy for the web app.
The optional shared key is server-to-server only. Never put it in NEXT_PUBLIC env.
"""

import asyncio
import hmac
import os

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

MAX_BODY = 1_048_576


class PlanningBoundary:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app
        self.active = 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/v1/"):
            await self.app(scope, receive, send)
            return
        headers = dict(scope.get("headers", []))
        key = os.environ.get("TIDEFORGE_API_KEY")
        if key and not hmac.compare_digest(headers.get(b"x-tideforge-key", b""), key.encode()):
            await JSONResponse({"reason": "AUTH_REQUIRED"}, status_code=401)(scope, receive, send)
            return
        if self.active >= 2:
            await JSONResponse({"reason": "BUSY_RETRY"}, status_code=429)(scope, receive, send)
            return
        self.active += 1
        try:
            chunks = bytearray()
            try:
                async with asyncio.timeout(10):
                    while True:
                        message = await receive()
                        if message["type"] == "http.disconnect":
                            return
                        chunks.extend(message.get("body", b""))
                        if len(chunks) > MAX_BODY:
                            await JSONResponse({"reason": "LIMIT_EXCEEDED"}, status_code=413)(
                                scope, receive, send
                            )
                            return
                        if not message.get("more_body", False):
                            break
            except TimeoutError:
                await JSONResponse({"reason": "TIMEOUT"}, status_code=408)(scope, receive, send)
                return
            consumed = False

            async def bounded_receive() -> Message:
                nonlocal consumed
                if consumed:
                    return await receive()
                consumed = True
                return {"type": "http.request", "body": bytes(chunks), "more_body": False}

            await self.app(scope, bounded_receive, send)
        finally:
            self.active -= 1
