"""MCP server that lets an AI assistant query your Morolo documents.

It signs in to the Morolo API as you, so it sees only your documents, and its tools
return types, positions and scores but never document text.
"""

import os
from typing import Any, Literal

import httpx
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("morolo")


class MoroloClient:
    """Signs in on first use and again when the token expires."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._http = httpx.Client(
            base_url=os.getenv("MOROLO_URL", "http://localhost:8000"),
            timeout=30,
            transport=transport,
        )

    def _sign_in(self) -> None:
        response = self._http.post(
            "/auth/login",
            json={
                "username": os.environ["MOROLO_USERNAME"],
                "password": os.environ["MOROLO_PASSWORD"],
            },
        )
        if response.status_code != 200:
            raise RuntimeError("Morolo sign-in failed; check MOROLO_USERNAME and MOROLO_PASSWORD")
        self._http.headers["Authorization"] = f"Bearer {response.json()['access_token']}"

    def get(self, path: str, **params: Any) -> Any:
        if "Authorization" not in self._http.headers:
            self._sign_in()
        response = self._http.get(path, params=params)
        if response.status_code == 401:
            self._sign_in()
            response = self._http.get(path, params=params)
        if response.is_error:
            raise RuntimeError(f"Morolo returned {response.status_code}: {response.text[:200]}")
        return response.json()


client = MoroloClient()


@mcp.tool()
def get_document_risk_score(doc_id: str) -> dict:
    """Risk score (0-100), risk band and count per personal-data type for one document."""
    return client.get(f"/risk-score/{doc_id}")


@mcp.tool()
def list_pii_entities(doc_id: str) -> list[dict]:
    """Type, position and confidence of each detection in one document, without the values."""
    return client.get(f"/documents/{doc_id}/entities")


@mcp.tool()
def query_pii_documents(
    risk_band: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"], limit: int = 10
) -> list[dict]:
    """Your documents in one risk band, newest first."""
    return client.get("/documents", risk_band=risk_band, limit=limit)


if __name__ == "__main__":
    mcp.run()
