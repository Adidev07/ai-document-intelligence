"""Local browser-origin and bounded request-body safeguards; not authentication."""

import time
from collections import OrderedDict, deque

from starlette.datastructures import Headers
from starlette.responses import JSONResponse


class LocalRequestGuard:
    def __init__(self, app, frontend_origin, max_upload_mb):
        self.app = app
        self.origin = frontend_origin
        self.upload_limit = max_upload_mb * 1024 * 1024 + 65536
        self.buckets = OrderedDict()

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            return await self.app(scope, receive, send)
        headers = Headers(scope=scope)
        origin = headers.get("origin")
        same_origin = f"{scope['scheme']}://{headers.get('host', '')}"
        if origin and origin not in {self.origin, same_origin}:
            return await JSONResponse({"detail": "Browser origin is not allowed"}, status_code=403)(
                scope, receive, send
            )
        if scope["method"] not in {"POST", "PUT", "PATCH", "DELETE"}:
            return await self.app(scope, receive, send)
        if not origin and headers.get("sec-fetch-site") == "cross-site":
            return await JSONResponse(
                {"detail": "Cross-site mutation is not allowed"}, status_code=403
            )(scope, receive, send)
        now = time.monotonic()
        while self.buckets and next(iter(self.buckets.values()))[-1] < now - 60:
            self.buckets.popitem(last=False)
        key = (scope.get("client") or ("local",))[0]
        bucket = self.buckets.pop(key, deque())
        while bucket and bucket[0] < now - 60:
            bucket.popleft()
        limited = len(bucket) >= 30
        if not limited:
            bucket.append(now)
        self.buckets[key] = bucket
        if len(self.buckets) > 1000:
            self.buckets.popitem(last=False)
        if limited:
            return await JSONResponse(
                {"detail": "Request limit reached. Try again in a minute."},
                status_code=429,
                headers={"Retry-After": "60"},
            )(scope, receive, send)
        limit = self.upload_limit if scope["path"] == "/api/v1/documents/upload" else 65536
        try:
            declared = int(headers.get("content-length", "0"))
            if declared < 0:
                raise ValueError
        except ValueError:
            return await JSONResponse({"detail": "Invalid Content-Length"}, status_code=400)(
                scope, receive, send
            )
        if declared > limit:
            return await JSONResponse(
                {"detail": "Request body exceeds configured limit"}, status_code=413
            )(scope, receive, send)
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            part = message.get("body", b"")
            if len(body) + len(part) > limit:
                return await JSONResponse(
                    {"detail": "Request body exceeds configured limit"}, status_code=413
                )(scope, receive, send)
            body.extend(part)
            if not message.get("more_body", False):
                break
        delivered = False

        async def replay():
            nonlocal delivered
            if not delivered:
                delivered = True
                return {"type": "http.request", "body": bytes(body), "more_body": False}
            return await receive()

        return await self.app(scope, replay, send)
