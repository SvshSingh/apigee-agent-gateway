"""The rules, checked against a running Apigee runtime."""
import json
import os
import sys
import time
import uuid
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from tools.gateway import credentials

pytestmark = pytest.mark.gateway


def prompt(text):
    return {"contents": [{"role": "user", "parts": [{"text": text}]}]}


# --- who is calling

def test_no_token(anonymous):
    assert anonymous.get("/fleet/v1/robots").status_code == 401


def test_made_up_token(anonymous):
    assert anonymous.get("/fleet/v1/robots", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_wrong_secret(anonymous):
    r = anonymous.post("/oauth/v1/token", auth=(credentials("reader-agent")[0], "wrong"),
                       data={"grant_type": "client_credentials"})
    assert r.status_code == 401


def test_cannot_ask_for_a_scope_its_products_do_not_give(anonymous):
    r = anonymous.post("/oauth/v1/token", auth=credentials("reader-agent"),
                       data={"grant_type": "client_credentials", "scope": "fleet.write"})
    assert r.status_code >= 400 or "fleet.write" not in r.json().get("scope", "")


def test_backend_refuses_calls_that_skip_the_gateway():
    assert httpx.get("http://localhost:9001/robots").status_code == 401


def test_caller_cannot_forge_the_backend_identity(anonymous):
    assert anonymous.get("/fleet/v1/robots", headers={"X-Gateway-Identity": "forged"}).status_code == 401


# --- what it may do

def test_reader_reads(agent):
    assert len(agent("reader-agent").request("GET", "/fleet/v1/robots").json()) == 8


def test_reader_cannot_command_a_robot(agent):
    before = agent("reader-agent").request("GET", "/fleet/v1/robots/r2").json()
    r = agent("reader-agent").request("POST", "/fleet/v1/robots/r2/commands", json={"action": "stop"})
    assert r.status_code in (401, 403)
    assert agent("reader-agent").request("GET", "/fleet/v1/robots/r2").json() == before


def test_operator_commands_and_the_backend_knows_who_did(agent):
    r = agent("operator-agent").request("POST", "/fleet/v1/robots/r4/commands", json={"action": "charge"})
    assert (r.status_code, r.json()) == (202, {"robot_id": "r4", "state": "charging", "requested_by": "operator-agent"})


def test_operation_that_is_not_published(agent):
    assert agent("reader-agent").request("GET", "/fleet/v1/docs").status_code in (401, 403, 404)


# --- what it sees

@pytest.mark.parametrize("path", ["/orders/v1/orders/o1", "/orders/v1/orders"])
def test_contacts_are_masked(agent, path):
    r = agent("reader-agent").request("GET", path)
    assert r.status_code == 200
    assert "@example.com" not in r.text and "+91" not in r.text and "***" in r.text


def test_contacts_are_shown_to_support(agent):
    r = agent("support-agent").request("GET", "/orders/v1/orders/o1")
    assert r.json()["customer"]["email"] == "customer1@example.com"


def test_graphql(agent):
    r = agent("reader-agent").request("POST", "/orders/v1/graphql", json={"query": "{orders{id lines{sku}}}"})
    assert len(r.json()["data"]["orders"]) == 12


def test_graphql_too_deep(agent):
    r = agent("reader-agent").request("POST", "/orders/v1/graphql", json={"query": "{a{b{c{d{e{f}}}}}}"})
    assert r.status_code >= 400 and "data" not in r.text


# --- how much

def test_request_quota(agent):
    # This quota restarts on the clock minute, so do not begin just before one.
    left = 60 - time.time() % 60
    if left < 10:
        time.sleep(left + 1)
    codes = [agent("trial-agent").request("GET", "/fleet/v1/robots").status_code for _ in range(7)]
    assert codes == [200] * 5 + [429] * 2


def test_burst_is_stopped_for_the_agent_that_causes_it_only(agent):
    bursting, other = agent("support-agent"), agent("operator-agent")
    bursting.token()
    with ThreadPoolExecutor(20) as pool:
        answers = list(pool.map(lambda _: bursting.request("GET", "/orders/v1/orders/o1"), range(60)))
    stopped = [r for r in answers if r.status_code == 429]
    assert stopped and all("SpikeArrestViolation" in r.text for r in stopped)
    assert {r.status_code for r in answers} == {200, 429}
    assert other.request("GET", "/orders/v1/orders/o1").status_code == 200


def test_token_quota_blocks_before_the_model_is_called(agent):
    url, codes = "/llm/v1/models/gemini-flash:generateContent", []
    for _ in range(5):
        body = prompt(f"{uuid.uuid4()} one two three")
        codes.append(agent("trial-agent").request("POST", url, json=body).status_code)
    # 44 tokens an answer against 100 a minute: the third call crosses the limit, later ones are refused.
    assert codes == [200, 200, 200, 429, 429]


def test_repeated_prompt_is_answered_from_the_cache(agent):
    url, body = "/llm/v1/models/gemini-flash:generateContent", prompt(f"stock check {uuid.uuid4()}")
    before = httpx.get("http://localhost:9003/calls").json()["count"]
    first = agent("reader-agent").request("POST", url, json=body)
    second = agent("reader-agent").request("POST", url, json=body)
    assert first.status_code == second.status_code == 200
    assert second.json() == first.json() and second.headers["x-cache"] == "hit"
    assert httpx.get("http://localhost:9003/calls").json()["count"] == before + 1


def stream(client, text):
    """Status, and the arrival time and data of each event."""
    with client.http.stream("POST", "/llm/v1/models/gemini-flash:streamGenerateContent?alt=sse", json=prompt(text),
                            headers={"Authorization": f"Bearer {client.token()}"}) as r:
        data = (line[5:] for line in r.iter_lines() if line.startswith("data:"))
        return r.status_code, [(time.perf_counter(), json.loads(d)) for d in data]


def test_answers_are_streamed_not_buffered(agent):
    status, events = stream(agent("reader-agent"), "hello")
    assert status == 200 and len(events) == 4
    # The model sends an event every 0.2 s. If the gateway held them back, they would arrive together.
    assert events[-1][0] - events[0][0] > 0.4


def test_streamed_tokens_count_towards_the_quota(agent):
    codes = [stream(agent("stream-trial-agent"), "one two three four")[0] for _ in range(4)]
    assert codes == [200, 200, 200, 429]


# --- what the model sees

def test_personal_data_never_reaches_the_model(agent):
    text = "Mail a.k@example.com or +91 98000 00012, card 4111 1111 1111 1111"
    r = agent("reader-agent").request("POST", "/llm/v1/models/gemini-flash:generateContent", json=prompt(text))
    answer = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    assert answer == "Answer to: Mail [email] or [phone], card [card]"


@pytest.mark.parametrize("method", ["generateContent", "streamGenerateContent"])
def test_broken_prompt_is_refused(agent, method):
    client = agent("reader-agent")
    r = client.http.post(f"/llm/v1/models/gemini-flash:{method}", content=b'{"contents": [',
                         headers={"Authorization": f"Bearer {client.token()}", "Content-Type": "application/json"})
    assert r.status_code == 400


# --- agents

async def test_agent_over_mcp(agent):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    key, secret = credentials("reader-agent")
    env = os.environ | {"AGENT_KEY": key, "AGENT_SECRET": secret, "AGENT_SCOPE": "fleet.read orders.read"}
    server = StdioServerParameters(command=sys.executable, args=["-m", "agents.mcp_server"], env=env)
    async with stdio_client(server) as io:
        async with ClientSession(*io) as session:
            await session.initialize()
            assert not (await session.call_tool("list_robots", {})).isError
            order = await session.call_tool("get_order", {"order_id": "o3"})
            assert "***" in order.content[0].text
            blocked = await session.call_tool("command_robot", {"robot_id": "r1", "action": "stop"})
            assert blocked.isError and "gateway answered 40" in blocked.content[0].text
