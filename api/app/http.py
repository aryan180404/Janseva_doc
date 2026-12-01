"""HTTP clients for the services behind a conversation turn.

A citizen speaks for longer than httpx keeps an idle connection (5 seconds), so every turn used to
start with a new TLS handshake to each service, which is slow when the service is far away.
"""
from __future__ import annotations

import httpx

KEEP_SECONDS = 60.0
# The other side closed a kept connection while this process was idle.
_STALE = (httpx.RemoteProtocolError, httpx.ReadError, httpx.WriteError)


class Client(httpx.Client):
    """Keeps connections between turns, and repeats a request once if the kept connection had gone.

    ``repeat_posts`` is for services where asking twice changes nothing. Never for database inserts.
    """

    def __init__(self, *, repeat_posts: bool = False, **kwargs):
        kwargs.setdefault(
            "limits", httpx.Limits(max_connections=100, max_keepalive_connections=20, keepalive_expiry=KEEP_SECONDS)
        )
        super().__init__(**kwargs)
        self._repeat_posts = repeat_posts

    def send(self, request: httpx.Request, **kwargs) -> httpx.Response:
        try:
            return super().send(request, **kwargs)
        except _STALE:
            if request.method == "POST" and not self._repeat_posts:
                raise
            return super().send(request, **kwargs)
