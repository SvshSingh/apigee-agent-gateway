"""Run the three backend services on ports 9001-9003."""
import asyncio

import uvicorn

from services import fleet, llm_stub, orders


async def main():
    apps = ((fleet.app, 9001), (orders.app, 9002), (llm_stub.app, 9003))
    await asyncio.gather(*(uvicorn.Server(uvicorn.Config(a, host="0.0.0.0", port=p, log_level="warning")).serve()
                           for a, p in apps))


if __name__ == "__main__":
    asyncio.run(main())
