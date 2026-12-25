"""Backends on their own: no gateway needed."""
import time

import jwt
import pytest
from fastapi.testclient import TestClient

from services import auth, fleet, orders


def identity(key=auth.KEY, **claims):
    body = {"iss": "apigee-agent-gateway", "aud": "backends", "sub": "test", "exp": time.time() + 60} | claims
    return {"X-Gateway-Identity": jwt.encode(body, key, algorithm="HS256")}


def test_accepts_the_gateway():
    assert TestClient(fleet.app).get("/robots", headers=identity()).status_code == 200


@pytest.mark.parametrize("headers", [
    {}, identity(key="x" * 40), identity(exp=time.time() - 60), identity(aud="someone-else"), identity(iss="other"),
    {"X-Gateway-Identity": jwt.encode({"iss": "apigee-agent-gateway", "aud": "backends", "sub": "x",
                                       "exp": time.time() + 60}, None, algorithm="none")},
], ids=["none", "wrong key", "expired", "wrong audience", "wrong issuer", "unsigned"])
@pytest.mark.parametrize("app,path", [(fleet.app, "/robots"), (orders.app, "/orders")])
def test_rejects_everyone_else(app, path, headers):
    assert TestClient(app).get(path, headers=headers).status_code == 401


def test_graphql_needs_the_gateway_and_hides_contacts():
    c = TestClient(orders.app)
    assert c.post("/graphql", json={"query": "{orders{id}}"}).status_code == 401
    ok = c.post("/graphql", json={"query": '{orders(status:"packed"){id lines{sku}}}'}, headers=identity()).json()
    assert len(ok["data"]["orders"]) == 6
    bad = c.post("/graphql", json={"query": "{orders{customer{email}}}"}, headers=identity()).json()
    assert "Cannot query field" in bad["errors"][0]["message"]


def test_pages_do_not_overlap():
    c = TestClient(orders.app)
    first = c.get("/orders?limit=5", headers=identity()).json()
    second = c.get(f"/orders?limit=5&after={first[-1]['id']}", headers=identity()).json()
    assert not {o["id"] for o in first} & {o["id"] for o in second}
