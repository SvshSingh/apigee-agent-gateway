"""MCP server that gives an agent the fleet and orders APIs as tools, only through the gateway.

Every tool is offered to every agent. What an agent may do is decided by Apigee from its credentials, not by
this process, so a mistaken or manipulated agent still cannot use a tool it has no scope for.

    AGENT_KEY=... AGENT_SECRET=... AGENT_SCOPE="fleet.read orders.read" python -m agents.mcp_server
"""
import os

from mcp.server.fastmcp import FastMCP

from agents.client import GatewayClient

mcp = FastMCP("apigee-agent-gateway")
_client: GatewayClient | None = None


def call(method: str, path: str, **kw):
    global _client
    if _client is None:
        _client = GatewayClient(os.environ["AGENT_KEY"], os.environ["AGENT_SECRET"], os.environ["AGENT_SCOPE"])
    r = _client.request(method, path, **kw)
    if r.is_error:
        raise RuntimeError(f"gateway answered {r.status_code}: {r.text[:300]}")
    return r.json()


@mcp.tool()
def list_robots() -> list[dict]:
    """State and battery level of every robot."""
    return call("GET", "/fleet/v1/robots")


@mcp.tool()
def command_robot(robot_id: str, action: str) -> dict:
    """Make a robot stop, resume or charge."""
    return call("POST", f"/fleet/v1/robots/{robot_id}/commands", json={"action": action})


@mcp.tool()
def get_order(order_id: str) -> dict:
    """One order. Customer contact details are masked unless this agent may see them."""
    return call("GET", f"/orders/v1/orders/{order_id}")


if __name__ == "__main__":
    mcp.run()
