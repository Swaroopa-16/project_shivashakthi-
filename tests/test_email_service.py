import smtplib
from types import SimpleNamespace

from backend import email_service


class FakeSession:
    def add(self, notification) -> None:
        self.notification = notification

    def flush(self) -> None:
        pass

    def commit(self) -> None:
        pass

    def refresh(self, notification) -> None:
        pass


class FakeSMTP:
    def __init__(self, fail_on_send: bool = False, fail_login_attempts: int = 0) -> None:
        self.login_args = None
        self.fail_on_send = fail_on_send
        self.fail_login_attempts = fail_login_attempts
        self.login_calls = 0
        self.send_calls = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args) -> None:
        pass

    def ehlo(self) -> None:
        pass

    def starttls(self, **_kwargs) -> None:
        pass

    def login(self, username: str, password: str) -> None:
        self.login_calls += 1
        self.login_args = (username, password)
        if self.login_calls <= self.fail_login_attempts:
            raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")

    def send_message(self, _message) -> None:
        self.send_calls += 1
        if self.fail_on_send:
            raise smtplib.SMTPServerDisconnected("Connection unexpectedly closed")


def test_smtp_login_removes_gmail_app_password_grouping_spaces(monkeypatch) -> None:
    smtp = FakeSMTP()
    monkeypatch.setattr(email_service, "SMTP_EMAIL", "sender@example.com")
    monkeypatch.setattr(email_service, "SMTP_APP_PASSWORD", "abcd efgh ijkl mnop")
    monkeypatch.setattr(email_service, "SMTP_PORT", 587)
    monkeypatch.setattr(email_service.smtplib, "SMTP", lambda *_args, **_kwargs: smtp)

    notification = email_service.send_order_email(
        FakeSession(),
        SimpleNamespace(id="SSW-TEST-0001", client_email="client@example.com"),
        "Test subject",
        "Test body",
    )

    assert smtp.login_args == ("sender@example.com", "abcdefghijklmnop")
    assert notification.status == "sent"


def test_smtp_auth_disconnect_retries_before_sending(monkeypatch) -> None:
    smtp = FakeSMTP(fail_login_attempts=1)
    monkeypatch.setattr(email_service, "SMTP_EMAIL", "sender@example.com")
    monkeypatch.setattr(email_service, "SMTP_APP_PASSWORD", "abcdefghijklmnop")
    monkeypatch.setattr(email_service, "SMTP_PORT", 587)
    monkeypatch.setattr(email_service.smtplib, "SMTP", lambda *_args, **_kwargs: smtp)

    notification = email_service.send_order_email(
        FakeSession(),
        SimpleNamespace(id="SSW-TEST-0002", client_email="client@example.com"),
        "Test subject",
        "Test body",
    )

    assert notification.status == "sent"
    assert smtp.login_calls == 2
    assert smtp.send_calls == 1


def test_smtp_failure_identifies_the_delivery_phase(monkeypatch) -> None:
    smtp = FakeSMTP(fail_on_send=True)
    monkeypatch.setattr(email_service, "SMTP_EMAIL", "sender@example.com")
    monkeypatch.setattr(email_service, "SMTP_APP_PASSWORD", "abcdefghijklmnop")
    monkeypatch.setattr(email_service, "SMTP_PORT", 587)
    monkeypatch.setattr(email_service.smtplib, "SMTP", lambda *_args, **_kwargs: smtp)

    notification = email_service.send_order_email(
        FakeSession(),
        SimpleNamespace(id="SSW-TEST-0002", client_email="client@example.com"),
        "Test subject",
        "Test body",
    )

    assert notification.status == "failed"
    assert notification.error == "sending message: Connection unexpectedly closed"
    assert smtp.send_calls == 1
