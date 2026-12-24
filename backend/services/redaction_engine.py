"""Redaction engine for PII masking with multiple strategies."""

import hashlib
import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from uuid import UUID

from faker import Faker

from backend.core.types import RedactionLevel
from backend.services.pii_detector import PIIEntity

logger = logging.getLogger(__name__)


MARKER = "[REDACTED]"


class RedactionIncompleteError(Exception):
    """Personal data was still detectable after redaction."""


@dataclass
class RedactionResult:
    """Result of redaction operation."""

    redacted_text: str
    # SHA-256(original value) -> replacement
    audit_mapping: dict[str, str]
    entities_redacted: int
    # "start:end" of each input entity -> SHA-256 of the original span that covered it
    offset_to_hash: dict[str, str] = field(default_factory=dict)
    # (original start, original end, redacted start, redacted end) per replacement
    spans: list[tuple[int, int, int, int]] = field(default_factory=list)


def _merge(entities: list[PIIEntity]) -> list[tuple[int, int, str]]:
    """Union overlapping entities; the most confident one names the merged span."""
    merged: list[list] = []
    for e in sorted(entities, key=lambda e: e.start_offset):
        if merged and e.start_offset < merged[-1][1]:
            last = merged[-1]
            last[1] = max(last[1], e.end_offset)
            if e.confidence > last[3]:
                last[2], last[3] = e.entity_type, e.confidence
        else:
            merged.append([e.start_offset, e.end_offset, e.entity_type, e.confidence])
    return [(start, end, kind) for start, end, kind, _ in merged]


class RedactionEngine:
    """Engine for redacting PII from text using various strategies."""

    def __init__(self):
        self.faker = Faker()
        from backend.services.indian_id_provider import IndianIDProvider

        self.faker.add_provider(IndianIDProvider)

    def redact(
        self, text: str, entities: list[PIIEntity], level: RedactionLevel
    ) -> RedactionResult:
        """Replace every entity, merging overlaps so offsets stay valid."""
        level = RedactionLevel(level)
        parts: list[str] = []
        length = cursor = 0
        result = RedactionResult("", {}, len(entities))

        for start, end, kind in _merge(entities):
            original = text[start:end]
            if level == RedactionLevel.LIGHT:
                replacement = self._apply_light_redaction(original)
            elif level == RedactionLevel.FULL:
                replacement = MARKER
            else:
                replacement = self._apply_synthetic_redaction(original, kind)

            digest = hashlib.sha256(original.encode()).hexdigest()
            result.audit_mapping[digest] = replacement
            for e in entities:
                if start <= e.start_offset < end:
                    result.offset_to_hash[f"{e.start_offset}:{e.end_offset}"] = digest

            parts += [text[cursor:start], replacement]
            out_start = length + start - cursor
            length = out_start + len(replacement)
            result.spans.append((start, end, out_start, length))
            cursor = end

        result.redacted_text = "".join(parts) + text[cursor:]
        return result

    def redact_and_verify(
        self,
        text: str,
        entities: list[PIIEntity],
        level: RedactionLevel,
        detect: Callable[[str], list[PIIEntity]],
        max_passes: int = 5,
    ) -> tuple[RedactionResult, list[PIIEntity]]:
        """Redact, scan the output again, and redact anything still found.

        Returns the result and the full entity list. Raises RedactionIncompleteError
        if personal data is still detectable after ``max_passes``.
        """
        entities = self._with_repeats(text, entities)
        for _ in range(max_passes):
            result = self.redact(text, entities, level)
            residual = self._residual(result, detect(result.redacted_text))
            if not residual:
                return result, entities
            entities = self._with_repeats(text, entities + residual)
        raise RedactionIncompleteError("Personal data was still detectable after redaction")

    @staticmethod
    def _with_repeats(text: str, entities: list[PIIEntity]) -> list[PIIEntity]:
        """Add every other occurrence of each detected value."""
        seen = {(e.start_offset, e.end_offset) for e in entities}
        output = list(entities)
        for e in entities:
            value = text[e.start_offset : e.end_offset]
            if len(value) < 5:
                continue
            at = text.find(value)
            while at != -1:
                if (at, at + len(value)) not in seen:
                    seen.add((at, at + len(value)))
                    output.append(replace(e, start_offset=at, end_offset=at + len(value)))
                at = text.find(value, at + len(value))
        return output

    @staticmethod
    def _residual(result: RedactionResult, found: list[PIIEntity]) -> list[PIIEntity]:
        """Parts of ``found`` outside our replacements, in original-text offsets."""
        residual = []
        for e in found:
            pieces = [(e.start_offset, e.end_offset)]
            for _, _, out_start, out_end in result.spans:
                pieces = [
                    piece
                    for start, end in pieces
                    for piece in (
                        [(start, end)]
                        if end <= out_start or start >= out_end
                        else [(start, out_start), (out_end, end)]
                    )
                    if piece[0] < piece[1]
                ]
            for start, end in pieces:
                if sum(c.isalnum() for c in result.redacted_text[start:end]) < 2:
                    continue
                shift = 0
                for _, o_end, _, r_end in result.spans:
                    if r_end <= start:
                        shift = o_end - r_end
                residual.append(replace(e, start_offset=start + shift, end_offset=end + shift))
        return residual

    def _apply_light_redaction(self, value: str) -> str:
        """Preserve first 2 + last 2 chars, mask middle with *.

        Falls back to FULL for values shorter than 5 chars.

        Examples:
          "1234567890" → "12******90"
          "ABCDE1234F" → "AB******4F"
          "1234"       → MARKER
        """
        if len(value) < 5:
            return MARKER
        middle_length = len(value) - 4
        return f"{value[:2]}{'*' * middle_length}{value[-2:]}"

    def _apply_synthetic_redaction(self, value: str, entity_type: str) -> str:
        """Replace with a format-matching synthetic value using Faker + IndianIDProvider."""
        try:
            if entity_type == "AADHAAR":
                if "-" in value:
                    return self.faker.aadhaar(format="hyphen")
                elif " " in value:
                    return self.faker.aadhaar(format="space")
                else:
                    return self.faker.aadhaar(format="plain")
            elif entity_type == "PAN":
                return self.faker.pan()
            elif entity_type == "DRIVING_LICENSE":
                return self.faker.driving_license()
            elif entity_type in ("EMAIL_ADDRESS", "EMAIL"):
                return self.faker.email()
            elif entity_type in ("PHONE_NUMBER", "PHONE"):
                return self.faker.phone_number()
            elif entity_type == "PERSON":
                return self.faker.name()
            else:
                logger.warning(f"Unknown entity type for synthetic redaction: {entity_type}")
                return MARKER
        except Exception as e:
            logger.error(f"Synthetic redaction failed for {entity_type}: {e}")
            return MARKER

    def generate_report(
        self,
        job_id: UUID,
        filename: str,
        redaction_level: RedactionLevel,
        result: RedactionResult,
        entities: list[PIIEntity],
        risk_score_before: float,
        risk_score_after: float,
    ) -> dict:
        """Generate redaction report JSON.

        Replacements are looked up by offset, so no original value is stored.
        """
        pii_instances = []
        for entity in entities:
            span_key = f"{entity.start_offset}:{entity.end_offset}"
            original_hash = result.offset_to_hash.get(span_key)
            redacted_value = (
                result.audit_mapping.get(original_hash, MARKER)
                if original_hash
                else MARKER
            )
            pii_instances.append({
                "entity_type": entity.entity_type,
                "start_offset": entity.start_offset,
                "end_offset": entity.end_offset,
                "confidence": entity.confidence,
                "redacted_value": redacted_value,
            })

        return {
            "document_id": str(job_id),
            "filename": filename,
            "redaction_level": redaction_level.value,
            "timestamp": datetime.now(UTC).isoformat(),
            "pii_instances": pii_instances,
            "total_entities_redacted": result.entities_redacted,
            "risk_score_before": risk_score_before,
            "risk_score_after": risk_score_after,
            "audit_mapping_count": len(result.audit_mapping),
        }
