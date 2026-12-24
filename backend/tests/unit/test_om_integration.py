"""OpenMetadata client against a fake server."""

import json

import httpx
import pytest

from backend.services.om_integration import TAG_MAP, OMIntegrationService
from backend.services.pii_detector import PIIDetector


class FakeOM:
    def __init__(self, fail_on: str = ""):
        self.calls, self.fail_on = [], fail_on

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/api/v1")
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, path, body))
        if self.fail_on and path.startswith(self.fail_on):
            return httpx.Response(500)
        return httpx.Response(
            200, json={"id": "id-1", "fullyQualifiedName": "morolo-docs.job", "tags": []}
        )


def service(fake: FakeOM) -> OMIntegrationService:
    return OMIntegrationService(transport=httpx.MockTransport(fake))


def test_every_detected_type_has_a_tag():
    assert set(TAG_MAP) == set(PIIDetector.ENTITY_WEIGHTS)


def test_document_is_registered_with_risk_and_tags():
    fake = FakeOM()
    result = service(fake).register_document("job", "key", 42.4, "HIGH", ["EMAIL", "PAN"])
    assert result == {"id": "id-1", "fqn": "morolo-docs.job"}
    patch = next(body for method, _, body in fake.calls if method == "PATCH")
    assert patch[0]["value"]["riskScore"] == 42
    assert {p["value"]["tagFQN"] for p in patch[1:]} == {TAG_MAP["EMAIL"], TAG_MAP["PAN"]}


def test_errors_are_raised_so_the_task_retries():
    with pytest.raises(httpx.HTTPStatusError):
        service(FakeOM(fail_on="/containers")).register_document("job", "key", 1, "LOW", [])
