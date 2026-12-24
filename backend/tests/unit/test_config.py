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


@pytest.mark.parametrize("scheme", ["postgres", "postgresql", "postgresql+asyncpg"])
def test_platform_database_urls_are_accepted(scheme):
    config = Settings(JWT_SECRET_KEY="k" * 32, DATABASE_URL=f"{scheme}://u:p@host/db")
    assert config.DATABASE_URL == "postgresql+asyncpg://u:p@host/db"
