import time
from types import SimpleNamespace
from fastapi import HTTPException
from fastapi.security import HTTPAuthorizationCredentials
import pytest

import auth
import database


def test_base64_roundtrip_all_padding_lengths():
    for sample in [b"", b"a", b"ab", b"abc", b"hello-world-jwt-payload"]:
        encoded = auth._b64_encode(sample)
        assert "=" not in encoded
        assert auth._b64_decode(encoded) == sample


def test_create_and_decode_valid_token():
    user = {"id": 42, "email": "alice@fta.dev", "role": "MANAGER"}
    token = auth.create_access_token(user)
    payload = auth.decode_access_token(token)
    assert payload is not None
    assert payload["sub"] == "42"
    assert payload["email"] == "alice@fta.dev"
    assert payload["role"] == "MANAGER"
    assert payload["exp"] > int(time.time())


def test_decode_access_token_rejects_tampered_and_malformed_tokens():
    user = {"id": 1, "email": "alice@fta.dev", "role": "MANAGER"}
    token = auth.create_access_token(user)
    h, p, s = token.split(".")

    # Tampered signature and payload
    tampered_sig = f"{h}.{p}.{'A' * len(s)}"
    tampered_payload = f"{h}.{auth._b64_encode(b'{\"sub\":\"999\",\"exp\":9999999999}')}.{s}"

    assert auth.decode_access_token(tampered_sig) is None
    assert auth.decode_access_token(tampered_payload) is None
    assert auth.decode_access_token("") is None
    assert auth.decode_access_token("only-one-part") is None
    assert auth.decode_access_token("a.b.c.d") is None
    assert auth.decode_access_token("!!!.@@@.###") is None
    assert auth.decode_access_token(None) is None  # type: ignore[arg-type]


def test_decode_access_token_rejects_expired_token(monkeypatch):
    user = {"id": 1, "email": "alice@fta.dev", "role": "MANAGER"}
    now = 1_700_000_000
    monkeypatch.setattr(auth.time, "time", lambda: now)
    token = auth.create_access_token(user)

    monkeypatch.setattr(auth.time, "time", lambda: now + auth.TOKEN_TTL_SECONDS + 5)
    assert auth.decode_access_token(token) is None


def test_serialize_user_strips_password_hash():
    raw = {
        "id": 1,
        "full_name": "Alice",
        "email": "alice@fta.dev",
        "password_hash": "secret-hash",
        "role": "MANAGER",
        "specialty": "Engineering Manager",
        "created_at": "2026-01-01T00:00:00",
    }
    serialized = auth.serialize_user(raw)
    assert "password_hash" not in serialized
    assert serialized == {
        "id": 1,
        "full_name": "Alice",
        "email": "alice@fta.dev",
        "role": "MANAGER",
        "specialty": "Engineering Manager",
        "created_at": "2026-01-01T00:00:00",
    }


def test_get_current_user_missing_invalid_missing_user_and_valid():
    with pytest.raises(HTTPException) as exc:
        auth.get_current_user(None)
    assert exc.value.status_code == 401

    with pytest.raises(HTTPException) as exc:
        auth.get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=""))
    assert exc.value.status_code == 401

    with pytest.raises(HTTPException) as exc:
        auth.get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials="bad.token.here"))
    assert exc.value.status_code == 401

    ghost_token = auth.create_access_token({"id": 9999, "email": "ghost@fta.dev", "role": "EMPLOYEE"})
    with pytest.raises(HTTPException) as exc:
        auth.get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=ghost_token))
    assert exc.value.status_code == 401

    created = database.create_user("Alice", "alice@fta.dev", "pass1234")
    valid_token = auth.create_access_token(created)
    current = auth.get_current_user(HTTPAuthorizationCredentials(scheme="Bearer", credentials=valid_token))
    assert current["id"] == created["id"]
    assert "password_hash" not in current


def test_require_manager_allows_manager_and_blocks_non_manager():
    mgr = {"id": 1, "role": "MANAGER"}
    emp = {"id": 2, "role": "EMPLOYEE"}
    assert auth.require_manager(mgr) == mgr

    for invalid_user in [emp, {"id": 3, "role": "manager"}, {"id": 4}]:
        with pytest.raises(HTTPException) as exc:
            auth.require_manager(invalid_user)
        assert exc.value.status_code == 403
