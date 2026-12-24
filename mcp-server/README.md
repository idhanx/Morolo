# Morolo MCP server

Lets an AI assistant ask about your Morolo documents: "Which of my documents are critical?",
"What was found in document X?"

It signs in to the Morolo API as you, so it can see only your documents. The tools return
types, positions and scores, never document text.

| Tool | Returns |
|---|---|
| `query_pii_documents(risk_band, limit)` | Your documents in a risk band |
| `get_document_risk_score(doc_id)` | Score, band and count per type |
| `list_pii_entities(doc_id)` | Type, position and confidence of each detection |

## Setup

```bash
python -m venv .venv && .venv/bin/pip install -r requirements.txt
```

Client configuration:

```json
{
  "mcpServers": {
    "morolo": {
      "command": "/path/to/Morolo/mcp-server/.venv/bin/python",
      "args": ["/path/to/Morolo/mcp-server/server.py"],
      "env": {
        "MOROLO_URL": "http://localhost:8000",
        "MOROLO_USERNAME": "you",
        "MOROLO_PASSWORD": "your password"
      }
    }
  }
}
```

Tests: `pip install pytest pytest-asyncio && pytest mcp-server` from the repository root.
