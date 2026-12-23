"""All account data lives under tmp_path; no network or native vault access."""

from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import requests

from thu_learn import auth


@pytest.fixture
def env(monkeypatch, tmp_path):
    monkeypatch.setattr(auth.profiles, "USERS_DIR", tmp_path)
    monkeypatch.setattr(auth.profiles, "set_current_user", Mock())
    monkeypatch.setattr(auth.sys, "stdin", SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    monkeypatch.setattr(auth, "prompt_password", lambda: "dummy-password")
    store = Mock()
    store.get_password.return_value = "dummy-password"
    monkeypatch.setattr(auth, "backend", lambda: store)

    def deny(*args, **kwargs):
        raise AssertionError("unexpected network access")

    monkeypatch.setattr(requests.Session, "request", deny)
    state = SimpleNamespace(
        store=store, mode="ok", attempts=0, paths=auth.profiles.profile_paths("demo")
    )

    def login(sso, realm, interaction, **kwargs):
        state.attempts += 1
        assert interaction.passwd_fn() == "dummy-password"
        if state.mode == "wrong":
            raise auth.BadCredentials("dummy-password")
        if state.mode == "challenge":
            interaction.on_2fa_choice({})
        sso.http.cookies.set("XSRF-TOKEN", "demo-token", domain=realm.cookie_domain)

    monkeypatch.setattr(auth.LearnSession, "ensure_realm", login)

    def get(session, *args, **kwargs):
        if state.mode == "outage":
            raise requests.Timeout("sensitive URL")
        if state.mode == "server":
            return SimpleNamespace(status_code=503, headers={}, is_redirect=False)
        return SimpleNamespace(
            status_code=200,
            headers={},
            is_redirect=False,
            json=lambda: {"result": {"id": "test"}},
        )

    monkeypatch.setattr(requests.Session, "get", get)
    return state


def test_reuse_without_opening_keyring(env):
    auth.connect("setup", "demo")
    env.store.set_password.assert_called_once_with(
        auth.SERVICE, "demo", "dummy-password"
    )
    assert "dummy-password" not in env.paths.session.read_text()
    assert auth.connect("status", "demo")["session"] == "valid"
    assert auth.connect("auto", "demo")[0] == "demo"
    env.store.get_password.assert_not_called()
    assert env.attempts == 1


def test_no_consent_or_failed_login_never_saves(env, monkeypatch):
    monkeypatch.setattr("builtins.input", lambda prompt: "n")
    assert not auth.connect("setup", "demo")["keyring_enabled"]
    env.mode = "wrong"
    monkeypatch.setattr("builtins.input", lambda prompt: "y")
    with pytest.raises(auth.LoginError, match="密码错误"):
        auth.connect("setup", "demo")
    env.store.set_password.assert_not_called()


def test_concurrent_refresh_once(env):
    auth.connect("setup", "demo")
    env.paths.session.unlink()
    with ThreadPoolExecutor(4) as pool:
        results = list(pool.map(lambda _: auth.connect("auto", "demo")[0], range(4)))
    assert results == ["demo"] * 4 and env.attempts == 2
    env.store.get_password.assert_called_once_with(auth.SERVICE, "demo")


@pytest.mark.parametrize("mode", ["server", "outage"])
def test_outage_never_prompts(env, mode):
    auth.connect("setup", "demo")
    env.mode = mode
    old = env.paths.session.read_bytes()
    with pytest.raises(auth.LoginError, match="检查网络"):
        auth.connect("auto", "demo")
    assert env.paths.session.read_bytes() == old
    env.store.get_password.assert_not_called()


@pytest.mark.parametrize("mode", ["wrong", "challenge"])
def test_pause_after_failed_silent_login(env, mode):
    auth.connect("setup", "demo")
    env.paths.session.unlink()
    env.mode = mode
    for _ in range(2):
        with pytest.raises(auth.LoginError) as err:
            auth.connect("auto", "demo")
        assert "dummy-password" not in str(err.value)
    assert env.attempts == 2
    env.mode = "ok"
    assert (
        auth.connect("refresh" if mode == "challenge" else "setup", "demo")["session"]
        == "valid"
    )


def test_logout_pauses_and_forget_keeps_session(env):
    auth.connect("setup", "demo")
    auth.connect("logout", "demo")
    assert not env.paths.session.exists()
    with pytest.raises(auth.LoginError):
        auth.connect("auto", "demo")
    env.store.get_password.assert_not_called()
    auth.connect("refresh", "demo")
    assert auth.connect("forget", "demo")["session_kept"]
    env.store.delete_password.assert_called_once_with(auth.SERVICE, "demo")
    assert not auth.connect("status", "demo")["keyring_enabled"]


def test_other_user_cannot_use_enabled_credentials(env):
    auth.connect("setup", "demo")
    with pytest.raises(auth.LoginError):
        auth.connect("auto", "other")
    env.store.get_password.assert_not_called()


def test_noninteractive_setup_rejected(env, monkeypatch):
    monkeypatch.setattr(auth.sys.stdin, "isatty", lambda: False)
    with pytest.raises(auth.LoginError):
        auth.connect("setup", "demo")
    assert env.attempts == 0


def test_expired_session_uses_sdk_callback(env, monkeypatch):
    auth.connect("setup", "demo")
    monkeypatch.setattr(auth.LearnSession, "ensure_realm", auth.SsoSession.ensure_realm)
    real_get = requests.Session.get

    def expired(session, url, **kwargs):
        if session.cookies.get("XSRF-TOKEN") == "demo-token":
            return SimpleNamespace(status_code=401)
        return real_get(session, url, **kwargs)

    monkeypatch.setattr(requests.Session, "get", expired)
    form = SimpleNamespace(url=auth.LEARN_REALM.entry_url, text="<form></form>")
    monkeypatch.setattr(auth.LearnSession, "_fetch_form_direct", lambda self, url: form)

    def post(self, url, *, password, **kwargs):
        assert password == "dummy-password"
        self.http.cookies.set(
            "XSRF-TOKEN", "renewed", domain=auth.LEARN_REALM.cookie_domain
        )
        return SimpleNamespace(status_code=302, text="", headers={})

    monkeypatch.setattr(auth.LearnSession, "_password_post", post)
    _, session = auth.connect("auto", "demo")
    assert session._cached_password is None
    assert auth.connect("status", "demo")["session"] == "valid"
    env.store.get_password.assert_called_once_with(auth.SERVICE, "demo")


def test_trusted_redirect_skips_password(env):
    s = auth.LearnSession()
    s.http.cookies.set("XSRF-TOKEN", "demo", domain=auth.LEARN_REALM.cookie_domain)
    s._submit_password_and_finish(SimpleNamespace(url="https://learn.tsinghua.edu.cn/"))
    with pytest.raises(auth.LoginError):
        s._submit_password_and_finish(
            SimpleNamespace(url="https://other.example/login/form/")
        )
