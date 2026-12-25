"""
Client for the data service (mcp_server). The gateway and every agent read and write production data
through this one object. The service runs in this process, so a call costs no network round trip.

    from agent.mcp_client import mcp
    scene = await mcp.get(f"/scenes/{scene_id}")
"""

from __future__ import annotations

from typing import Any

import httpx

from mcp_server.main import app


class DataError(Exception):
    """The data service refused a request. `detail` is safe to show to the user."""

    def __init__(self, status: int, detail: Any):
        super().__init__(str(detail))
        self.status, self.detail = status, detail


class MCPClient:
    async def request(self, method: str, path: str, *, params: dict | None = None, json: Any = None) -> Any:

        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://data") as client:
            response = await client.request(
                method, path, params={k: v for k, v in (params or {}).items() if v is not None}, json=json
            )
        if response.is_error:
            raise DataError(response.status_code, response.json().get("detail", "Request failed"))
        return response.json()

    async def get(self, path: str, **params) -> Any:
        return await self.request("GET", path, params=params)

    async def post(self, path: str, json: Any = None) -> Any:
        return await self.request("POST", path, json=json)

    async def put(self, path: str, json: Any) -> Any:
        return await self.request("PUT", path, json=json)

    async def patch(self, path: str, json: Any) -> Any:
        return await self.request("PATCH", path, json=json)

    async def delete(self, path: str) -> Any:
        return await self.request("DELETE", path)


mcp = MCPClient()
