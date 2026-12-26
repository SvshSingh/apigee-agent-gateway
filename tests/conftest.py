import httpx
import pytest

from agents.client import GATEWAY, GatewayClient
from tools.gateway import credentials

SCOPES = {
    "reader-agent": "fleet.read orders.read llm.invoke",
    "operator-agent": "fleet.read fleet.write orders.read",
    "support-agent": "orders.read orders.pii",
    "trial-agent": "fleet.read llm.invoke",
    "stream-trial-agent": "llm.invoke",
}


@pytest.fixture(scope="session")
def agent():
    clients = {}

    def get(name: str) -> GatewayClient:
        if name not in clients:
            clients[name] = GatewayClient(*credentials(name), SCOPES[name])
        return clients[name]
    return get


@pytest.fixture(scope="session")
def anonymous():
    with httpx.Client(base_url=GATEWAY, timeout=30) as c:
        yield c
