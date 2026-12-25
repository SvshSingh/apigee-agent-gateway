"""HTTP client for one agent. It holds that agent's own credentials and knows only the gateway's address."""
import os
import time

import httpx

GATEWAY = os.environ.get("GATEWAY_URL", "http://localhost:8998")


class GatewayClient:
    def __init__(self, key: str, secret: str, scope: str, base_url: str = GATEWAY):
        self._auth, self._scope = (key, secret), scope
        self._token, self._expires = "", 0.0
        self.http = httpx.Client(base_url=base_url, timeout=30)

    def token(self) -> str:
        if time.time() >= self._expires:
            r = self.http.post("/oauth/v1/token", auth=self._auth,
                               data={"grant_type": "client_credentials", "scope": self._scope})
            r.raise_for_status()
            body = r.json()
            self._token, self._expires = body["access_token"], time.time() + int(body["expires_in"]) - 60
        return self._token

    def request(self, method: str, path: str, **kw) -> httpx.Response:
        return self.http.request(method, path, headers={"Authorization": f"Bearer {self.token()}"}, **kw)
