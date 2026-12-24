import secrets
from collections import deque
from collections.abc import Callable
from ipaddress import IPv4Address, IPv4Network
from threading import Lock
from time import monotonic

from fastapi import Request, Response
from starlette.concurrency import run_in_threadpool

_PRIVATE = tuple(map(IPv4Network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))
_COOKIE = "__Host-outtray"
_SESSION_SECONDS = 12 * 60 * 60
PASSWORD_BYTES = 256


def private_ipv4(value: str) -> bool:
    try:
        ip = IPv4Address(value)
    except ValueError:
        return False
    return any(ip in network for network in _PRIVATE)


class LanAccess:
    def __init__(self, host: str, verify: Callable[[str], bool]):
        self.host = host
        self._verify = verify
        self._login_lock = Lock()
        self._failures: deque[float] = deque()
        self._session_lock = Lock()
        self._sessions: dict[str, float] = {}

    def permits(self, req: Request) -> bool:
        return (
            req.scope["scheme"] == "https"
            and req.headers.getlist("host") == [self.host]
            and req.client is not None
            and private_ipv4(req.client.host)
        )

    async def login(self, req: Request) -> Response:
        lengths = req.headers.getlist("content-length")
        if len(lengths) != 1 or "transfer-encoding" in req.headers:
            return Response(status_code=411)
        length = lengths[0]
        if len(length) > 3 or not length.isdecimal() or int(length) > PASSWORD_BYTES:
            return Response(status_code=413)
        body = bytearray()
        async for chunk in req.stream():
            if len(body) + len(chunk) > PASSWORD_BYTES:
                return Response(status_code=413)
            body.extend(chunk)
        try:
            password = body.decode()
        except UnicodeDecodeError:
            return Response(status_code=400)
        return await run_in_threadpool(self._login, password)

    def _login(self, password: str) -> Response:
        with self._login_lock:
            cutoff = monotonic() - 60
            while self._failures and self._failures[0] <= cutoff:
                self._failures.popleft()
            if len(self._failures) >= 5:
                return Response(status_code=429, headers={"Retry-After": "60"})
            if not self._verify(password):
                self._failures.append(monotonic())
                return Response(status_code=401)

        token = secrets.token_urlsafe(32)
        with self._session_lock:
            if len(self._sessions) >= 64:
                self._sessions.pop(next(iter(self._sessions)))
            self._sessions[token] = monotonic() + _SESSION_SECONDS
        response = Response(status_code=204)
        response.set_cookie(
            _COOKIE,
            token,
            max_age=_SESSION_SECONDS,
            secure=True,
            httponly=True,
            samesite="strict",
        )
        return response

    def authenticated(self, req: Request) -> bool:
        with self._session_lock:
            return self._sessions.get(req.cookies.get(_COOKIE, ""), 0) > monotonic()

    def logout(self, req: Request) -> Response:
        with self._session_lock:
            self._sessions.pop(req.cookies.get(_COOKIE, ""), None)
        response = Response(status_code=204)
        response.delete_cookie(_COOKIE, secure=True, httponly=True, samesite="strict")
        return response
