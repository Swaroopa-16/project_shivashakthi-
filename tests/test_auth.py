from backend.auth import SESSION_MAX_AGE_SECONDS, create_session_token, read_session_token


def test_signed_sessions_expire_and_reject_tampering() -> None:
    secret = "test-session-secret-must-be-at-least-32-chars"
    now = 1_000_000
    token = create_session_token("owner", "owner", secret, now=now)

    user = read_session_token(token, secret, now=now + 1)
    assert user is not None
    assert (user.username, user.role) == ("owner", "owner")
    assert read_session_token(token, secret, now=now + SESSION_MAX_AGE_SECONDS) is None

    payload, signature = token.split(".", 1)
    changed_signature = ("A" if signature[0] != "A" else "B") + signature[1:]
    assert read_session_token(f"{payload}.{changed_signature}", secret, now=now) is None
