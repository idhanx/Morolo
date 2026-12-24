"""The application must not start with a missing or published secret."""

import pytest
from pydantic import ValidationError

from backend.core.config import Settings


@pytest.mark.parametrize(
    "secret", ["", "short", "change-this-secret-key-in-production",
               "your-secret-key-change-this-in-production"]
)
def test_unsafe_secrets_are_refused(secret):
    with pytest.raises(ValidationError, match="JWT_SECRET_KEY"):
        Settings(JWT_SECRET_KEY=secret)
