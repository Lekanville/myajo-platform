"""Unit and integration tests for application configuration and production security invariants."""

import unittest
from pydantic import ValidationError

from backend.app.core.config import Settings


class TestSettingsSecurity(unittest.TestCase):
    def test_development_defaults_are_permitted(self):
        """In development mode, default development credentials and secret keys must be permitted."""
        settings = Settings(ENVIRONMENT="development")
        self.assertEqual(settings.ENVIRONMENT, "development")
        self.assertIn("postgres", settings.DATABASE_URL)
        self.assertGreaterEqual(len(settings.SECRET_KEY), 32)

    def test_testing_defaults_are_permitted(self):
        """In testing mode, test suite defaults are permitted."""
        settings = Settings(ENVIRONMENT="testing")
        self.assertEqual(settings.ENVIRONMENT, "testing")

    def test_production_rejects_default_secret_key(self):
        """In production mode, using the default development SECRET_KEY must raise a ValidationError."""
        with self.assertRaises(ValidationError) as ctx:
            Settings(
                ENVIRONMENT="production",
                SECRET_KEY="myajo_jwt_secret_key_change_in_production_min32chars",
                DATABASE_URL="postgresql+asyncpg://app_user:StrongPassword123!@db-prod.internal:5432/myajo",
            )
        self.assertIn("Insecure default SECRET_KEY detected in production", str(ctx.exception))

    def test_production_rejects_short_secret_key(self):
        """In production mode, a secret key with length < 32 characters must raise a ValidationError."""
        with self.assertRaises(ValidationError) as ctx:
            Settings(
                ENVIRONMENT="production",
                SECRET_KEY="too-short-secret-key",
                DATABASE_URL="postgresql+asyncpg://app_user:StrongPassword123!@db-prod.internal:5432/myajo",
            )
        self.assertIn("SECRET_KEY is too short", str(ctx.exception))

    def test_production_rejects_default_postgres_user_or_password(self):
        """In production mode, default credentials like ':postgres@' must raise a ValidationError."""
        with self.assertRaises(ValidationError) as ctx:
            Settings(
                ENVIRONMENT="production",
                SECRET_KEY="a_very_secure_random_and_long_secret_key_for_prod_123456",
                DATABASE_URL="postgresql+asyncpg://postgres:postgres@db-prod.internal:5432/myajo",
            )
        self.assertIn("Insecure database pattern ':postgres@'", str(ctx.exception))

    def test_production_rejects_localhost_database(self):
        """In production mode, loopback hosts (@localhost or @127.0.0.1) must raise a ValidationError."""
        with self.assertRaises(ValidationError) as ctx:
            Settings(
                ENVIRONMENT="production",
                SECRET_KEY="a_very_secure_random_and_long_secret_key_for_prod_123456",
                DATABASE_URL="postgresql+asyncpg://app_user:StrongPassword123!@localhost:5432/myajo",
            )
        self.assertIn("Insecure database pattern '@localhost'", str(ctx.exception))

    def test_staging_enforces_same_security_rules(self):
        """Staging must enforce the same fail-fast security constraints as production."""
        with self.assertRaises(ValidationError) as ctx:
            Settings(
                ENVIRONMENT="staging",
                SECRET_KEY="short",
                DATABASE_URL="postgresql+asyncpg://app_user:StrongPassword123!@db-stage.internal:5432/myajo",
            )
        self.assertIn("SECRET_KEY is too short", str(ctx.exception))

    def test_valid_production_configuration_passes(self):
        """A hardened configuration with strong credentials and long secret key must succeed."""
        settings = Settings(
            ENVIRONMENT="production",
            SECRET_KEY="a_very_secure_random_and_long_secret_key_for_prod_123456",
            DATABASE_URL="postgresql+asyncpg://app_user:StrongPassword123!@db-prod.internal:5432/myajo_prod",
        )
        self.assertEqual(settings.ENVIRONMENT, "production")
        self.assertEqual(
            settings.SECRET_KEY,
            "a_very_secure_random_and_long_secret_key_for_prod_123456",
        )
        self.assertIn("db-prod.internal", settings.DATABASE_URL)


if __name__ == "__main__":
    unittest.main()
