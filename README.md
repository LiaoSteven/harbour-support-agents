# Harbour Support Agents

A multi-agent console for a fictional Hong Kong subscription business. An order specialist and a policy specialist work concurrently, then an evidence reviewer assembles a support response and streams each step to the browser.

- **LangGraph** routes the case and joins two bounded specialist branches.
- **MCP** exposes read-only order and policy tools through a local stdio server. The authenticated account determines order lookup scope.
- **Redis** stores the most recently verified order per account and session, with a 30-minute TTL. The lightweight native setup can use in-process memory.
- **FastAPI and SSE** deliver route, receipt, evidence review and final events. Timeouts produce a degraded answer and an explicit human handoff. A local JSONL audit records run metadata.

![Support console showing two specialist receipts and the final answer](docs/images/console.png)

## Run locally

Start with Docker Compose for Redis-backed memory:

```sh
docker compose up --build
```

Open [localhost:8072](http://localhost:8072). Redis is reachable on the Compose network. The application port is bound to loopback.

For a lightweight Windows PowerShell run with Python 3.12:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn support_agents.api:create_app --factory --host 127.0.0.1 --port 8072
```

On macOS or Linux use `.venv/bin/python`. Set `SUPPORT_REDIS_URL` to use an existing Redis instance with the native app. The local API browser is at [localhost:8072/docs](http://localhost:8072/docs).

## Try a five-minute demo

1. As **Alice**, select **Order + refund** and run it. The trace shows two MCP receipts, an evidence review and a result about order HBR-1042 and the 14-day return window.
2. Select **Follow-up** and run it. The order specialist can reuse the verified order from this session. Start a **New session** and repeat the follow-up to see what happens without context.
3. Use **Unavailable order** as Alice. Switch to Bob and select **Order + refund**. The order specialist can retrieve HBR-2099 only within Bob’s account.
4. To see a controlled failure with the native setup, restart with `SUPPORT_TOOL_TIMEOUT=0.01`. The run returns a degraded result and handoff flag when the MCP subprocess exceeds the deadline.

Demo accounts are `alice / alice-demo` and `bob / bob-demo`. The page switches accounts for you in demo mode.

## Verify and learn

```sh
python -m unittest discover -s tests -v
```

Set `SUPPORT_TEST_REDIS_URL` to enable the Redis integration test. The GitHub Actions job supplies a Redis service. [Step-by-step learning guide in Chinese](docs/LEARN.zh-CN.md) · [Acceptance criteria](SPEC.md)

The default route uses deterministic rules. To try an LLM route, configure `SUPPORT_LLM_MODEL`, `SUPPORT_LLM_API_KEY` and `SUPPORT_LLM_BASE_URL` for a compatible Chat Completions endpoint. Routing output is restricted to known roles and topics. The MCP client receives identity from the server, and the final response uses verified receipts. The project demonstrates production-oriented controls against fictional data in a local deployment.
