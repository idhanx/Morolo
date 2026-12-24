"""Optional OpenMetadata integration over its REST API (written for v1.3).

Every method raises on failure, so callers can retry instead of recording success.
"""

import logging
from functools import lru_cache
from typing import Any
from urllib.parse import quote

import httpx
from pybreaker import CircuitBreaker

from backend.core.config import settings

logger = logging.getLogger(__name__)

SERVICE = "morolo-docs"
CLASSIFICATION = "MoroloPII"

# (tag name, parent FQN, description), parents first
_TAGS = [
    ("Sensitive", None, "Personal data that needs protection"),
    ("IndianGovtID", "MoroloPII.Sensitive", "Indian government identifiers"),
    ("ContactInfo", "MoroloPII.Sensitive", "Contact details"),
    ("Aadhaar", "MoroloPII.Sensitive.IndianGovtID", "Aadhaar number"),
    ("PAN", "MoroloPII.Sensitive.IndianGovtID", "Permanent Account Number"),
    ("DrivingLicense", "MoroloPII.Sensitive.IndianGovtID", "Driving licence number"),
    ("Email", "MoroloPII.Sensitive.ContactInfo", "Email address"),
    ("Phone", "MoroloPII.Sensitive.ContactInfo", "Phone number"),
]

# Keys are the detector's normalised entity types.
TAG_MAP = {
    "AADHAAR": "MoroloPII.Sensitive.IndianGovtID.Aadhaar",
    "PAN": "MoroloPII.Sensitive.IndianGovtID.PAN",
    "DRIVING_LICENSE": "MoroloPII.Sensitive.IndianGovtID.DrivingLicense",
    "EMAIL": "MoroloPII.Sensitive.ContactInfo.Email",
    "PHONE": "MoroloPII.Sensitive.ContactInfo.Phone",
    "PERSON": "MoroloPII.Sensitive",
}

_PROPERTIES = [
    ("riskScore", "integer", "Morolo risk score (0-100)"),
    ("riskBand", "string", "LOW, MEDIUM, HIGH or CRITICAL"),
    ("detectedPiiTypes", "string", "Detected personal data types"),
    ("redactionLevel", "string", "none, LIGHT, FULL or SYNTHETIC"),
]


def is_enabled() -> bool:
    """OpenMetadata is used only when a token is configured."""
    return bool(settings.OM_TOKEN and settings.OM_HOST)


class OMIntegrationService:
    """Registers documents as Container entities with tags, risk and lineage."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._http = httpx.Client(
            base_url=f"{settings.OM_HOST.rstrip('/').removesuffix('/api/v1')}/api/v1",
            headers={"Authorization": f"Bearer {settings.OM_TOKEN}"},
            timeout=30,
            transport=transport,
        )
        self._breaker = CircuitBreaker(
            fail_max=settings.CIRCUIT_BREAKER_FAIL_MAX,
            reset_timeout=settings.CIRCUIT_BREAKER_RESET_TIMEOUT,
        )
        self._ready = False

    def _send(self, method: str, path: str, **kwargs: Any) -> dict:
        response = self._http.request(method, path, **kwargs)
        response.raise_for_status()
        return response.json() if response.content else {}

    def _call(self, method: str, path: str, **kwargs: Any) -> dict:
        return self._breaker.call(self._send, method, path, **kwargs)

    def bootstrap(self) -> None:
        """Create the storage service, tags and custom properties once per process."""
        if self._ready:
            return
        self._call(
            "PUT",
            "/services/storageServices",
            json={
                "name": SERVICE,
                "serviceType": "CustomStorage",
                "description": "Documents scanned by Morolo",
                "connection": {"config": {"type": "CustomStorage"}},
            },
        )
        self._call(
            "PUT",
            "/classifications",
            json={"name": CLASSIFICATION, "description": "Personal data found by Morolo"},
        )
        for name, parent, description in _TAGS:
            body = {"name": name, "description": description, "classification": CLASSIFICATION}
            self._call("PUT", "/tags", json=body | ({"parent": parent} if parent else {}))

        container_type = self._call("GET", "/metadata/types/name/container")["id"]
        for name, kind, description in _PROPERTIES:
            type_id = self._call("GET", f"/metadata/types/name/{kind}")["id"]
            self._call(
                "PUT",
                f"/metadata/types/{container_type}",
                json={
                    "name": name,
                    "description": description,
                    "propertyType": {"id": type_id, "type": "type"},
                },
            )
        self._ready = True

    def register_document(
        self,
        job_id: str,
        storage_key: str,
        risk_score: float,
        risk_band: str,
        pii_types: list[str],
        redaction_level: str = "none",
    ) -> dict:
        """Create or update a container and return ``{"id", "fqn"}``.

        Named by job ID, not filename: filenames repeat and can hold personal data.
        """
        self.bootstrap()
        redacted = redaction_level != "none"
        name = f"{job_id}-redacted" if redacted else job_id
        self._call(
            "PUT",
            "/containers",
            json={
                "name": name,
                "displayName": f"Document {job_id[:8]}{' (redacted)' if redacted else ''}",
                "service": SERVICE,
                "sourceUrl": storage_key,
                "description": f"Risk {risk_band} ({risk_score:.0f}/100). Managed by Morolo.",
            },
        )
        path = f"/containers/name/{quote(f'{SERVICE}.{name}', safe='')}"
        container = self._call("GET", path, params={"fields": "tags,extension"})
        present = {tag["tagFQN"] for tag in container.get("tags") or []}
        wanted = {TAG_MAP[t] for t in pii_types if t in TAG_MAP}
        patch: list[dict] = [
            {
                "op": "add",
                "path": "/extension",
                "value": {
                    "riskScore": round(risk_score),
                    "riskBand": risk_band,
                    "detectedPiiTypes": ", ".join(sorted(pii_types)) or "none",
                    "redactionLevel": redaction_level,
                },
            }
        ]
        patch += [
            {
                "op": "add",
                "path": "/tags/-",
                "value": {
                    "tagFQN": fqn,
                    "source": "Classification",
                    "labelType": "Automated",
                    "state": "Confirmed",
                },
            }
            for fqn in sorted(wanted - present)
        ]
        self._call(
            "PATCH",
            f"/containers/{container['id']}",
            json=patch,
            headers={"Content-Type": "application/json-patch+json"},
        )
        return {"id": container["id"], "fqn": container["fullyQualifiedName"]}

    def add_lineage(self, original_id: str, redacted_id: str, level: str) -> None:
        """Link the original container to its redacted copy."""
        self._call(
            "PUT",
            "/lineage",
            json={
                "edge": {
                    "fromEntity": {"id": original_id, "type": "container"},
                    "toEntity": {"id": redacted_id, "type": "container"},
                    "lineageDetails": {"description": f"Redacted by Morolo ({level})"},
                }
            },
        )


@lru_cache(maxsize=1)
def get_om_service() -> OMIntegrationService:
    """Shared client, so the circuit breaker sees every call in this process."""
    return OMIntegrationService()
