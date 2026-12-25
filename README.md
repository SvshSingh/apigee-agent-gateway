# Apigee gateway for AI agents

AI agents that call company APIs need limits that do not depend on the agent behaving well. This project puts **Apigee** in front of two APIs and a language model. Each agent has its own credentials, and the gateway decides what it may call, how often, how many model tokens it may use, and which customer data it sees.

Every rule below is tested in CI against Google's Apigee runtime, using the public [Apigee emulator](https://docs.cloud.google.com/apigee/docs/api-platform/local-development/vscode/manage-apigee-emulator).

```mermaid
flowchart LR
  A[Agent] -->|MCP| M[MCP server]
  M -->|OAuth 2.0 token| G
  subgraph G[Apigee]
    direction TB
    S1[authenticate<br/>token, spike arrest, quota] --> P[proxy<br/>scope, masking, GraphQL limits,<br/>LLM token quota, prompt cache]
    P --> S2[identify-to-backend<br/>signed 1-minute JWT]
  end
  G --> F[Fleet API]
  G --> O[Orders API<br/>REST and GraphQL]
  G --> L[LLM<br/>stand-in for Gemini]
```

## What each agent can do

| Agent | May | May not |
|---|---|---|
| `reader-agent` | See robots and orders, use the LLM | Command a robot, see customer contact details |
| `operator-agent` | See robots and orders, command robots | See customer contact details |
| `support-agent` | See orders with contact details | See robots |
| `trial-agent` | 5 fleet calls and 100 LLM tokens a minute | More than that |

These limits live in API products and scopes ([products.json](src/tests/test/products.json)), so changing what an agent may do needs no code.

## How it works

- **Tokens.** OAuth 2.0 client credentials, one client per agent. An agent cannot get a scope that its products do not include.
- **Backends trust only the gateway.** Apigee removes the caller's token and adds a JWT that lasts one minute and names the agent. The services check its signature, issuer, audience and expiry, so calling them directly fails, and they know which agent asked.
- **Masking.** A [JavaScript policy](src/main/apigee/apiproxies/orders-v1/apiproxy/resources/jsc/mask-contacts.js) hides emails and phone numbers unless the token has `orders.pii`. If it cannot read a response, it returns an error instead of the data.
- **GraphQL.** Queries deeper than four levels stop at the gateway. Contact details are not in the GraphQL schema at all.
- **LLM traffic.** `PromptTokenLimit` limits bursts and `LLMTokenQuota` limits tokens per product. A repeated prompt is answered from the cache, which is separate for each agent so one agent never receives another's answer.
- **MCP.** The [MCP server](agents/mcp_server.py) offers every tool to every agent and leaves the decision to Apigee. A manipulated agent can ask to stop a robot, but the gateway refuses.
- **The specs match the proxies.** CI fails if an operation in the [OpenAPI files](openapi) is not routed by the proxy with the same path and method.

## Results

From [results/measurements.json](results/measurements.json), on a GitHub-hosted runner:

| | |
|---|---|
| Added by the gateway, median | 21 ms |
| Added by the gateway, 95th percentile | 44 ms |
| Repeated LLM prompt, from the cache | 18 ms |
| Same prompt, from the model stand-in | 433 ms |

The emulator runs its database and runtime in one container on a shared machine, so these are not production figures. The stand-in model waits 400 ms by design, so the useful number is the 18 ms.

## Run it

Needs Docker with about 4 GB of memory, and Python 3.12.

```bash
pip install -r requirements.txt
python -m tools.serve &            # the backends, ports 9001-9003
python -m tools.gateway start      # the Apigee emulator
python -m tools.gateway deploy     # proxies, products and apps
pytest                             # 35 tests, 20 of them through Apigee
python -m tools.measure
```

## What has not been done

- It has run on the Apigee emulator, not in an Apigee X organisation on Google Cloud. The bundles use the standard layout. An organisation would also need a hostname, HTTPS target servers and its own signing key.
- The model is a stand-in with Gemini's request and response format, so that token limits can be tested exactly. No real model has been called.
- The cache matches identical prompts. Apigee's semantic cache also matches similar ones, but needs Vertex AI embeddings and Vector Search.
- The emulator has no analytics dashboards.

## Things I learned

- **Order matters more than policy.** My first version removed the caller's token before the scope check had read it, so every valid call failed. Authentication and backend identity are now two shared flows, one at each end.
- **Token limits act after the fact.** The gateway learns an answer's cost only when it arrives, so the call that crosses the limit still succeeds and the next one is refused. The test states that explicitly.
- **My own measurement was blocked by spike arrest.** Cached answers came back so fast that the script exceeded the burst limit.
