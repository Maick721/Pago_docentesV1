import pytest

from scripts import reset_user_password


def test_password_prompt_rejects_short_password(monkeypatch):
    monkeypatch.setattr(
        reset_user_password,
        "_hidden_input",
        lambda _prompt: "corta",
    )

    with pytest.raises(ValueError, match="al menos 8 caracteres"):
        reset_user_password.prompt_new_password()


def test_password_prompt_rejects_mismatched_confirmation(monkeypatch):
    responses = iter(("UnaClaveSegura123", "OtraClaveSegura123"))
    monkeypatch.setattr(
        reset_user_password,
        "_hidden_input",
        lambda _prompt: next(responses),
    )

    with pytest.raises(ValueError, match="no coinciden"):
        reset_user_password.prompt_new_password()
