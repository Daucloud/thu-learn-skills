"""Per-profile Web Learning sessions. Only explicit setup can persist a password."""

import getpass
import sys
import warnings
from dataclasses import replace
from types import SimpleNamespace
from urllib.parse import urljoin, urlsplit

import requests
from filelock import FileLock, Timeout
from thu_cli.cli.prompts import build_interaction
from thu_cli.config import profiles
from thu_cli.core.errors import AuthError, BadCredentials, CaptchaRequired
from thu_cli.core.realms import LEARN_REALM
from thu_cli.sdk.auth import AuthInteraction, AuthPolicy, Device, SsoSession
from thu_cli.services.auth import AuthService

SERVICE = "org.thu-learn-skills.learn"
SETUP = "请在本机终端运行 learnx auth setup"
CHALLENGE = "需要本人验证，请在本机终端运行 learnx auth refresh"
NETWORK = "无法确认网络学堂状态，请检查网络后重试，未清除会话"


class LoginError(RuntimeError):
    pass


class ChallengeRequired(LoginError):
    pass


class LearnSession(SsoSession):
    def _submit_password_and_finish(self, form_response, **kwargs):
        # The SDK follows redirects before invoking this hook. A trusted SSO
        # redirect may have already issued Learn cookies without a login form.
        target = urlsplit(form_response.url)
        if target.hostname == LEARN_REALM.cookie_domain and probe(self):
            return
        if (
            target.scheme != "https"
            or target.netloc != "id.tsinghua.edu.cn"
            or "/login/form/" not in target.path
        ):
            raise LoginError("统一认证页面异常，未发送密码")
        return super()._submit_password_and_finish(form_response, **kwargs)


def backend():
    # Explicit native backends only. Do not discover third-party file stores.
    if sys.platform == "darwin":
        from keyring.backends.macOS import Keyring
    elif sys.platform == "win32":
        from keyring.backends.Windows import WinVaultKeyring as Keyring
    elif sys.platform.startswith("linux"):
        from keyring.backends.SecretService import Keyring
    else:
        raise LoginError("此系统不支持安全存储，可用 learnx auth login")
    return Keyring()


def vault(action, user, password=None):
    try:
        store = backend()
        if action == "save":
            store.set_password(SERVICE, user, password)
        elif action == "forget":
            if store.get_password(SERVICE, user) is not None:
                store.delete_password(SERVICE, user)
        else:
            return store.get_password(SERVICE, user)
    except Exception:
        raise LoginError(
            "系统钥匙串不可用或被锁定，请解锁后重试，或用 learnx auth login"
        ) from None


def probe(sso):
    """Only explicit expiry should trigger a password attempt."""
    realm = LEARN_REALM
    token = sso.http.cookies.get("XSRF-TOKEN", domain=realm.cookie_domain)
    if not token:
        return False
    try:
        r = sso.http.get(
            realm.verify_url, params={"_csrf": token}, timeout=15, allow_redirects=False
        )
        if r.status_code in (401, 403):
            return False
        target = urlsplit(urljoin(realm.verify_url, r.headers.get("Location", "")))
        if (
            r.is_redirect
            and target.hostname in (realm.cookie_domain, "id.tsinghua.edu.cn")
            and (
                "login" in target.path.lower()
                or target.hostname == "id.tsinghua.edu.cn"
            )
        ):
            return False
        if r.status_code != 200:
            raise LoginError(NETWORK)
        if "html" in r.headers.get("Content-Type", "") and "login/form/" in r.text:
            return False
        if not r.json()["result"]["id"]:
            raise LoginError(NETWORK)
        return True
    except (requests.RequestException, TypeError, KeyError, ValueError):
        raise LoginError(NETWORK) from None


def challenge(*_):
    raise ChallengeRequired(CHALLENGE)


def prompt_password():
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        password = getpass.getpass("清华统一认证密码（隐藏输入）：")
    if not password:
        raise LoginError("密码不能为空")
    return password


def connect(action="auto", user=None):
    user = profiles.resolve_user(user)
    if not user and action == "setup" and sys.stdin.isatty():
        user = profiles.normalize_user(input("学号："))
    if not user:
        raise LoginError(SETUP)
    paths = profiles.profile_paths(user)
    paths.root.mkdir(parents=True, exist_ok=True, mode=0o700)
    try:
        with FileLock(str(paths.root / "learnx.lock"), timeout=45):
            return locked(action, user, paths)
    except Timeout:
        raise LoginError("另一进程正在登录，请稍后重试") from None
    except requests.RequestException:
        raise LoginError(NETWORK) from None
    except AuthError:
        raise LoginError(
            "统一认证未完成，请在本机终端运行 learnx auth refresh"
        ) from None


def locked(action, user, paths):
    enabled = paths.root / "learnx-keyring"
    blocked = paths.root / "learnx-paused"
    if action == "forget":
        enabled.unlink(missing_ok=True)
        vault("forget", user)
        return {"forgotten": True, "session_kept": paths.session.exists()}
    if action == "logout":
        blocked.write_text("logout")
        AuthService().logout(user)
        return {"logged_out": True, "auto_login": False}
    interactive = action in ("setup", "login", "refresh") and sys.stdin.isatty()
    if action == "setup" and not interactive:
        raise LoginError(SETUP)
    if action == "status" and not paths.session.exists():
        return dict(
            session="missing", keyring_enabled=enabled.exists(), paused=blocked.exists()
        )
    device = Device.load_or_create(paths.device)
    sso = LearnSession.load(paths.session, device=device)
    if sso and sso.username != user:
        raise LoginError("账号与缓存不匹配，请先检查当前账号")
    valid = bool(sso and action != "setup" and probe(sso))
    if action == "status":
        return dict(
            session="valid" if valid else "expired",
            keyring_enabled=enabled.exists(),
            paused=blocked.exists(),
        )
    if (
        action == "refresh"
        and blocked.exists()
        and blocked.read_text() == "password"
        and not valid
    ):
        raise LoginError(SETUP)
    if (action == "auto" or not interactive) and blocked.exists() and not valid:
        raise LoginError(SETUP if blocked.read_text() == "password" else CHALLENGE)
    remember = False
    secret = None
    if not valid:
        if action == "setup":
            remember = input(
                "将验证成功的密码保存到系统钥匙串？[y/N] "
            ).strip().lower() in ("y", "yes")
            secret = prompt_password()
        if not sso or action == "setup":
            sso = LearnSession(device=device)
            sso.username = user

        def password():
            if secret is not None:
                return secret
            if enabled.exists() and action != "login":
                saved = vault("read", user)
                if saved:
                    return saved
            if interactive:
                return prompt_password()
            raise LoginError(SETUP)

        if interactive:
            callbacks = build_interaction(
                SimpleNamespace(trust_device="ask"), paths.captcha
            )
            callbacks = replace(callbacks, passwd_fn=password)
        else:
            callbacks = AuthInteraction(
                passwd_fn=password, on_2fa_choice=challenge, on_captcha=challenge
            )
        try:
            sso.ensure_realm(
                LEARN_REALM, interaction=callbacks, policy=AuthPolicy(force_login=True)
            )
            if not probe(sso):
                raise LoginError(
                    "登录后未能验证网络学堂会话，请运行 learnx auth refresh"
                )
        except BadCredentials:
            if action != "setup":
                enabled.unlink(missing_ok=True)
            blocked.write_text("password")
            raise LoginError("密码错误，已暂停自动登录。" + SETUP) from None
        except (CaptchaRequired, ChallengeRequired):
            blocked.write_text("challenge")
            raise LoginError(CHALLENGE) from None
        finally:
            sso._cached_password = None
    if not valid:
        sso.save(paths.session)
    if action in ("setup", "login"):
        profiles.set_current_user(user)
    if action == "setup":
        enabled.unlink(missing_ok=True)
        if remember:
            vault("save", user, secret)
            enabled.touch(mode=0o600)
    if not valid or not blocked.exists() or blocked.read_text() != "password":
        blocked.unlink(missing_ok=True)
    if action == "auto":
        return user, sso
    return dict(session="valid", reused=valid, keyring_enabled=enabled.exists())
