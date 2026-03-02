"""
Unit tests for the BridgeIDE Doorman authentication service.

Covers: JWT operations, token encryption, Canvas link-header parsing,
OAuth URL generation, date formatting, role determination, and group-ID
extraction.
"""

import os
import sys

from cryptography.fernet import Fernet

# ---------------------------------------------------------------------------
# 1. Seed environment variables BEFORE any doorman module is imported,
#    because config.py validates them via Pydantic at module scope.
# ---------------------------------------------------------------------------
_TEST_SECRET = "super-secret-test-key-for-jwt-1234"  # >=32 bytes for HS256
_TEST_FERNET_KEY = Fernet.generate_key().decode()

os.environ.setdefault("CANVAS_BASE_URL", "https://canvas.example.com")
os.environ.setdefault("CANVAS_CLIENT_ID", "client123")
os.environ.setdefault("CANVAS_CLIENT_SECRET", "secret456")
os.environ.setdefault("CANVAS_REDIRECT_URI", "https://app.example.com/auth/callback")
os.environ.setdefault("FRONTEND_URL", "https://app.example.com")
os.environ.setdefault("DOORMAN_SECRET_KEY", _TEST_SECRET)
os.environ.setdefault("DOORMAN_TOKEN_ENCRYPTION_KEY", _TEST_FERNET_KEY)
os.environ.setdefault("DOORMAN_JWT_ALGORITHM", "HS256")
os.environ.setdefault("DOORMAN_JWT_EXPIRY_HOURS", "1")
os.environ.setdefault("DOORMAN_DATABASE_URL", "postgresql://localhost/test")
os.environ.setdefault("DOORMAN_HOST", "0.0.0.0")
os.environ.setdefault("DOORMAN_PORT", "8000")
os.environ.setdefault("DOORMAN_CORS_ORIGINS", "*")
os.environ.setdefault("DEV_AUTH_BYPASS", "true")

# ---------------------------------------------------------------------------
# 2. Put the doorman package root on sys.path so bare imports resolve.
#    From tests/test_doorman.py the doorman source lives at ../doorman/
# ---------------------------------------------------------------------------
_doorman_root = os.path.join(os.path.dirname(__file__), os.pardir, "doorman")
if os.path.abspath(_doorman_root) not in sys.path:
    sys.path.insert(0, os.path.abspath(_doorman_root))

# ---------------------------------------------------------------------------
# 3. Stub out the db module so main.py can be imported without a database.
# ---------------------------------------------------------------------------
from types import SimpleNamespace  # noqa: E402

sys.modules.setdefault("db", SimpleNamespace(
    get_or_create_user_by_canvas=None,
    get_or_create_user_by_email=None,
    get_user_by_id=None,
    get_user_refresh_token=None,
    clear_user_refresh_token=None,
))

# ---------------------------------------------------------------------------
# 4. Now it is safe to import the modules under test.
# ---------------------------------------------------------------------------
import time  # noqa: E402
from uuid import uuid4  # noqa: E402

import pytest  # noqa: E402

from auth_jwt import create_token, decode_token  # noqa: E402
from token_store import encrypt_refresh_token, decrypt_refresh_token  # noqa: E402
from canvas_client import _next_link, CanvasOAuth2  # noqa: E402
from main import _format_due, _role_from_enrollments, _group_ids  # noqa: E402


# ===================================================================
# Test Group 1 — JWT Token Operations (auth_jwt.py)
# ===================================================================
class TestJWT:
    """Verify JWT creation and validation in the Doorman auth module."""

    _uid = uuid4()
    _email = "student@university.edu"

    def test_create_and_decode_token_round_trip(self):
        """A freshly created token should decode back to the original claims."""
        token = create_token(user_id=self._uid, email=self._email)
        payload = decode_token(token)
        assert payload is not None
        assert payload["sub"] == str(self._uid)
        assert payload["email"] == self._email

    def test_decode_token_returns_none_for_invalid(self):
        """Malformed or tampered tokens must return None, never raise."""
        assert decode_token("not.a.real.token") is None
        assert decode_token("") is None

    def test_token_contains_expected_claims(self):
        """The JWT payload must include sub, email, iat, and exp claims."""
        token = create_token(user_id=self._uid, email=self._email)
        payload = decode_token(token)
        assert payload is not None
        for claim in ("sub", "email", "iat", "exp"):
            assert claim in payload, f"Missing claim: {claim}"
        # Expiration should be in the future
        assert payload["exp"] > int(time.time())


# ===================================================================
# Test Group 2 — Token Encryption (token_store.py)
# ===================================================================
class TestTokenEncryption:
    """Verify Fernet encryption/decryption of Canvas refresh tokens."""

    def test_encrypt_decrypt_round_trip(self):
        """Encrypting then decrypting a token must recover the plaintext."""
        original = "canvas-refresh-token-abc123"
        ciphertext = encrypt_refresh_token(original)
        assert ciphertext != original  # must actually be encrypted
        assert decrypt_refresh_token(ciphertext) == original

    def test_decrypt_empty_string_returns_empty(self):
        """An empty ciphertext is treated as a no-op and returned as-is."""
        assert decrypt_refresh_token("") == ""

    def test_decrypt_invalid_ciphertext_raises_valueerror(self):
        """Corrupt or wrong-key ciphertext must raise ValueError."""
        with pytest.raises(ValueError, match="Invalid refresh token"):
            decrypt_refresh_token("this-is-not-valid-ciphertext")


# ===================================================================
# Test Group 3 — Canvas Link-Header Parsing (canvas_client.py)
# ===================================================================
class TestNextLink:
    """Verify extraction of pagination URLs from HTTP Link headers."""

    def test_next_link_extracts_url(self):
        """Standard Canvas Link header with rel='next' returns the URL."""
        header = (
            '<https://canvas.example.com/api/v1/courses?page=2>; rel="next", '
            '<https://canvas.example.com/api/v1/courses?page=1>; rel="prev"'
        )
        assert _next_link(header) == "https://canvas.example.com/api/v1/courses?page=2"

    def test_next_link_returns_none_when_absent(self):
        """None header or a header without rel='next' returns None."""
        assert _next_link(None) is None
        assert _next_link('<https://example.com>; rel="prev"') is None

    def test_next_link_returns_none_for_empty_string(self):
        """An empty Link header string returns None."""
        assert _next_link("") is None


# ===================================================================
# Test Group 4 — OAuth URL Generation (canvas_client.py)
# ===================================================================
class TestOAuthURL:
    """Verify Canvas OAuth2 authorization URL construction."""

    _oauth = CanvasOAuth2(
        base_url="https://canvas.example.com",
        client_id="client123",
        client_secret="secret456",
        redirect_uri="https://app.example.com/callback",
    )

    def test_get_authorization_url_without_scope(self):
        """URL must contain client_id, response_type, and redirect_uri."""
        url = self._oauth.get_authorization_url()
        assert url.startswith("https://canvas.example.com/login/oauth2/auth?")
        assert "client_id=client123" in url
        assert "response_type=code" in url
        assert "redirect_uri=" in url
        assert "scope" not in url

    def test_get_authorization_url_with_scope(self):
        """When a scope is supplied it must appear in the query string."""
        url = self._oauth.get_authorization_url(scope="read_courses")
        assert "scope=read_courses" in url


# ===================================================================
# Test Group 5 — Date Formatting (main.py)
# ===================================================================
class TestFormatDue:
    """Verify human-readable formatting of ISO 8601 due-date strings."""

    def test_format_due_valid_iso_datetime(self):
        """A valid ISO datetime converts to 'Month DD, YYYY HH:MM AM/PM'."""
        result = _format_due("2025-03-15T14:30:00Z")
        assert "March" in result
        assert "2025" in result
        assert "02:30 PM" in result

    def test_format_due_none_returns_dash(self):
        """None input returns the em-dash placeholder."""
        assert _format_due(None) == "\u2014"

    def test_format_due_empty_string_returns_dash(self):
        """An empty string is treated like None."""
        assert _format_due("") == "\u2014"

    def test_format_due_invalid_string_returns_original(self):
        """An unparseable string is returned unchanged."""
        assert _format_due("not-a-date") == "not-a-date"


# ===================================================================
# Test Group 6 — Role Determination (main.py)
# ===================================================================
class TestRoleDetermination:
    """Verify Canvas enrollment role extraction logic."""

    def test_role_teacher(self):
        """An enrollment with type containing 'Teacher' maps to 'Teacher'."""
        enrollments = [{"user_id": 42, "type": "TeacherEnrollment"}]
        assert _role_from_enrollments(enrollments, canvas_id=42) == "Teacher"

    def test_role_student(self):
        """An enrollment with type containing 'Student' maps to 'Student'."""
        enrollments = [{"user_id": 7, "type": "StudentEnrollment"}]
        assert _role_from_enrollments(enrollments, canvas_id=7) == "Student"

    def test_role_ta(self):
        """An enrollment with type containing 'Ta' maps to 'TA'."""
        enrollments = [{"user_id": 10, "type": "TaEnrollment"}]
        assert _role_from_enrollments(enrollments, canvas_id=10) == "TA"

    def test_role_no_match_returns_dash(self):
        """When no enrollment matches the given canvas_id, return em-dash."""
        enrollments = [{"user_id": 99, "type": "StudentEnrollment"}]
        assert _role_from_enrollments(enrollments, canvas_id=1) == "\u2014"

    def test_role_empty_enrollments(self):
        """An empty enrollment list returns em-dash."""
        assert _role_from_enrollments([], canvas_id=1) == "\u2014"


# ===================================================================
# Test Group 7 — Group ID Extraction (main.py)
# ===================================================================
class TestGroupIds:
    """Verify extraction of group IDs from Canvas enrollment dicts."""

    def test_group_ids_from_top_level(self):
        """Group IDs at the top level of the enrollment dict are returned."""
        enrollment = {"group_ids": [10, 20, 30]}
        assert _group_ids(enrollment) == [10, 20, 30]

    def test_group_ids_from_nested_user(self):
        """Falls back to enrollment['user']['group_ids'] when top-level is absent."""
        enrollment = {"user": {"group_ids": [5, 15]}}
        assert _group_ids(enrollment) == [5, 15]

    def test_group_ids_empty_enrollment(self):
        """An enrollment with no group data returns an empty list."""
        assert _group_ids({}) == []

    def test_group_ids_filters_none_values(self):
        """None entries inside group_ids are silently dropped."""
        enrollment = {"group_ids": [1, None, 3]}
        assert _group_ids(enrollment) == [1, 3]
