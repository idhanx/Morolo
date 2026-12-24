"""Run a sample through a live Morolo server and check the result. Standard library only.

python scripts/smoke_test.py [http://localhost:8000]
"""

import json
import secrets
import sys
import time
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
VALUES = ["Rajesh Kumar", "9999 0000 1119", "ZZZPK1234Z", "rajesh.kumar@example.com"]


def call(method: str, path: str, body: dict | None = None, token: str = ""):
    request = urllib.request.Request(BASE + path, method=method)
    request.add_header("Content-Type", "application/json")
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    data = json.dumps(body).encode() if body is not None else None
    with urllib.request.urlopen(request, data, timeout=30) as response:
        raw = response.read()
        is_json = "json" in response.headers.get("Content-Type", "")
        return json.loads(raw) if is_json else raw


def wait_for(doc_id: str, wanted: str, token: str) -> dict:
    for _ in range(90):
        status = call("GET", f"/status/{doc_id}", token=token)
        if status["status"] == "FAILED":
            sys.exit(f"Processing failed: {status['error']}")
        if status["status"] == wanted:
            return status
        time.sleep(1)
    sys.exit(f"Timed out waiting for {wanted}")


if call("GET", "/health")["demo_mode"]:
    token = call("POST", "/auth/guest", {})["access_token"]
else:
    account = {"username": f"smoke-{secrets.token_hex(4)}", "password": secrets.token_hex(12)}
    token = call("POST", "/auth/register", account)["access_token"]

doc_id = call("POST", "/samples/employee-form.pdf", {}, token)["doc_id"]
status = wait_for(doc_id, "PII_DETECTED", token)
assert status["risk_band"] == "CRITICAL", status
print("detected:", status["pii_summary"])

call("POST", "/redact", {"doc_id": doc_id, "redaction_level": "FULL"}, token)
wait_for(doc_id, "COMPLETED", token)
text = call("GET", f"/documents/{doc_id}/text", token=token)
assert all(v in text["original"] and v not in text["redacted"] for v in VALUES)
assert call("GET", f"/documents/{doc_id}/download", token=token).startswith(b"%PDF")

try:
    call("GET", f"/status/{doc_id}")
    sys.exit("Status was readable without signing in")
except urllib.error.HTTPError as e:
    assert e.code == 401
call("DELETE", f"/documents/{doc_id}", token=token)
print("ok")
