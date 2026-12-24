"""Unit tests for PIIDetector."""

import pytest
from faker import Faker

from backend.services.indian_id_provider import IndianIDProvider
from backend.services.indian_id_recognizer import aadhaar_checksum_ok
from backend.services.pii_detector import PIIDetector


@pytest.fixture(scope="module")
def pii_detector():
    """Create PIIDetector instance."""
    return PIIDetector()


def test_detector_initialization(pii_detector):
    """Test that PIIDetector initializes correctly."""
    assert pii_detector is not None
    assert pii_detector.analyzer is not None


def test_detect_aadhaar_plain_format(pii_detector):
    """Test detection of Aadhaar in plain format."""
    text = "My Aadhaar number is 234567890123 for verification."

    result = pii_detector.detect(text)

    assert len(result.entities) > 0
    aadhaar_entities = [e for e in result.entities if e.entity_type == "AADHAAR"]
    assert len(aadhaar_entities) > 0
    assert aadhaar_entities[0].subtype == "IndianGovtID"


def test_detect_aadhaar_space_format(pii_detector):
    """Test detection of Aadhaar with spaces."""
    text = "My Aadhaar is 2345 6789 0123 please verify."

    result = pii_detector.detect(text)

    aadhaar_entities = [e for e in result.entities if e.entity_type == "AADHAAR"]
    assert len(aadhaar_entities) > 0


def test_detect_pan(pii_detector):
    """Test detection of PAN number."""
    text = "My PAN card number is ABCDE1234F for tax purposes."

    result = pii_detector.detect(text)

    pan_entities = [e for e in result.entities if e.entity_type == "PAN"]
    assert len(pan_entities) > 0
    assert pan_entities[0].subtype == "IndianGovtID"


def test_detect_driving_license(pii_detector):
    """Test detection of Driving License."""
    text = "My DL number is MH01 2023 1234567 for identification."

    result = pii_detector.detect(text)

    dl_entities = [e for e in result.entities if e.entity_type == "DRIVING_LICENSE"]
    assert len(dl_entities) > 0
    assert dl_entities[0].subtype == "IndianGovtID"


def test_detect_email(pii_detector):
    """Test detection of email addresses."""
    text = "Contact me at john.doe@example.com for details."

    result = pii_detector.detect(text)

    email_entities = [e for e in result.entities if e.entity_type == "EMAIL"]
    assert len(email_entities) == 1


def test_empty_text_returns_zero_risk(pii_detector):
    """Test that empty text returns zero risk score."""
    result = pii_detector.detect("")

    assert result.risk_score == 0.0
    assert len(result.entities) == 0


def test_no_pii_returns_low_risk(pii_detector):
    """Test that text without PII returns low risk."""
    text = "This is a normal document with no sensitive information."

    result = pii_detector.detect(text)

    assert result.risk_score < 25.0  # Should be LOW risk band


def test_multiple_aadhaar_increases_risk(pii_detector):
    """Test that multiple Aadhaar numbers increase risk score."""
    text_one = "Aadhaar: 234567890123"
    text_multiple = "Aadhaar: 234567890123, 345678901234, 456789012345"

    result_one = pii_detector.detect(text_one)
    result_multiple = pii_detector.detect(text_multiple)

    # Multiple entities should have higher risk (logarithmic scaling)
    assert result_multiple.risk_score > result_one.risk_score


def test_risk_band_thresholds(pii_detector):
    """Test that risk bands are correctly assigned."""
    # This is a basic test - actual risk scores depend on detection
    from backend.core.types import RiskBand

    # Test the _derive_risk_band method directly
    assert pii_detector._derive_risk_band(4.9) == RiskBand.LOW
    assert pii_detector._derive_risk_band(5.0) == RiskBand.MEDIUM
    assert pii_detector._derive_risk_band(15.0) == RiskBand.HIGH
    assert pii_detector._derive_risk_band(30.0) == RiskBand.CRITICAL


def test_confidence_threshold_filtering(pii_detector):
    """Test that confidence threshold filters low-confidence results."""
    text = "My Aadhaar is 234567890123"

    # High threshold should filter more results
    result_high = pii_detector.detect(text, confidence_threshold=0.9)
    result_low = pii_detector.detect(text, confidence_threshold=0.5)

    # Lower threshold should detect same or more entities
    assert len(result_low.entities) >= len(result_high.entities)


VALID = "999900001119"  # synthetic, valid checksum


@pytest.mark.parametrize(
    "text, kind, value",
    [
        (f"Proof {VALID}", "AADHAAR", VALID),
        ("Aadhaar 9999-0000-1119", "AADHAAR", "9999-0000-1119"),
        ("Holder: MH0220190000123", "DRIVING_LICENSE", "MH0220190000123"),
        ("DL No MH-02-2019-0000123", "DRIVING_LICENSE", "MH-02-2019-0000123"),
        ("Ring +91 98765 00000 today", "PHONE", "+91 98765 00000"),
        ("Contact 9876500000", "PHONE", "9876500000"),
        ("Applicant: Priya Sharma", "PERSON", "Priya Sharma"),
    ],
)
def test_supported_formats(pii_detector, text, kind, value):
    found = [(e.entity_type, text[e.start_offset : e.end_offset])
             for e in pii_detector.detect(text).entities]
    assert (kind, value) in found


@pytest.mark.parametrize(
    "text",
    [
        "Tracking 999900001118",  # checksum fails and nothing says Aadhaar
        "Order ID 100000000001",
        "Account reference 9876500000",
        "Part code ABC-1234",
        "XX0220190000123",  # XX is not a state
    ],
)
def test_lookalikes_are_ignored(pii_detector, text):
    assert pii_detector.detect(text).entities == []


@pytest.mark.parametrize(
    "text, kind",
    [
        ("ID 9999 0000 1 119", "AADHAAR"),
        ("PAN card ZZZPK12O4Z", "PAN"),
        ("Licence KLO120190000123", "DRIVING_LICENSE"),
        ("to arjun.gupta6 @example.com", "EMAIL"),
    ],
)
def test_ocr_mode_tolerates_misread_characters(pii_detector, text, kind):
    assert kind in pii_detector.detect(text, ocr=True).entity_counts


def test_checksum():
    assert aadhaar_checksum_ok("9999 0000 1119")
    # Verhoeff catches every single-digit error
    for i in range(12):
        for d in "0123456789":
            changed = VALID[:i] + d + VALID[i + 1 :]
            assert aadhaar_checksum_ok(changed) == (changed == VALID)


def test_synthetic_aadhaar_is_never_a_valid_number():
    faker = Faker()
    faker.add_provider(IndianIDProvider)
    assert not any(aadhaar_checksum_ok(faker.aadhaar()) for _ in range(500))
