"""MCP tools against a fake Morolo API."""

import asyncio

import httpx
import pytest
import server


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("MOROLO_USERNAME", "me")
    monkeypatch.setenv("MOROLO_PASSWORD", "secret")
    state = {"logins": 0, "requests": []}

    def handle(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/auth/login":
            state["logins"] += 1
            return httpx.Response(200, json={"access_token": f"token-{state['logins']}"})
        state["requests"].append(str(request.url))
        # The first token has expired
        if request.headers["Authorization"] == "Bearer token-1":
            return httpx.Response(401)
        if request.url.path == "/risk-score/missing":
            return httpx.Response(404, json={"detail": "Document not found"})
        return httpx.Response(200, json=[{"id": "1"}])

    monkeypatch.setattr(server, "client", server.MoroloClient(httpx.MockTransport(handle)))
    return state


def test_tools_are_listed():
    names = {tool.name for tool in asyncio.run(server.mcp.list_tools())}
    assert names == {"get_document_risk_score", "list_pii_entities", "query_pii_documents"}


def test_query_signs_in_again_when_the_token_expires(api):
    assert server.query_pii_documents("HIGH", 5) == [{"id": "1"}]
    assert api["logins"] == 2
    assert "risk_band=HIGH" in api["requests"][-1]


def test_missing_document_is_an_error(api):
    with pytest.raises(RuntimeError, match="404"):
        server.get_document_risk_score("missing")


def test_unknown_risk_band_is_refused(api):
    with pytest.raises(Exception, match="risk_band"):
        asyncio.run(server.mcp.call_tool("query_pii_documents", {"risk_band": "HUGE"}))
    assert api["requests"] == []
