"""Reads the quota of each service, with nothing but the standard library.

Rules every provider here follows:
- Logins are only read, never changed or renewed. Renewing one could sign you
  out of the tool that owns it, so an expired login is reported instead.
- A token only goes to the fixed address of its own service. Redirects are refused.
- Errors use our own words, so nothing private from an answer ends up in the cache.
"""
import base64
import json
import os
import shutil
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path

CLAUDE_URL = "https://api.anthropic.com/api/oauth/usage"
CODEX_URL = "https://chatgpt.com/backend-api/wham/usage"
GEMINI_URL = "https://cloudcode-pa.googleapis.com/v1internal:"
HTTP_TIMEOUT = 15
AGY_TIMEOUT = 60
MAX_ANSWER = 1024 * 1024


class QuotaError(Exception):
    """A problem to show to the user."""


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # urllib would send the token to the new address


OPENER = urllib.request.build_opener(NoRedirect)


def request(url, token, headers=None, body=None):
    data = None if body is None else json.dumps(body).encode()
    call = urllib.request.Request(url, data=data, headers={
        "Authorization": f"Bearer {token}", "Content-Type": "application/json",
        "User-Agent": "ascii-quota", **(headers or {})})
    try:
        with OPENER.open(call, timeout=HTTP_TIMEOUT) as answer:
            return json.loads(answer.read(MAX_ANSWER))
    except urllib.error.HTTPError as error:
        if error.code == 401:
            raise QuotaError("Login rejected. Sign in again with its own tool.") from None
        if error.code == 429:
            raise QuotaError("Too many requests, will retry later.") from None
        raise QuotaError(f"The service answered with error {error.code}.") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError):
        raise QuotaError("Could not connect.") from None


def read_login(path, hint):
    try:
        return json.loads(path.read_text())
    except FileNotFoundError:
        raise QuotaError(f"Not signed in. {hint}") from None
    except (OSError, ValueError):
        raise QuotaError("Could not read the login file.") from None


def check_expiry(expires, hint):
    if expires and expires <= time.time():
        raise QuotaError(f"Login expired. {hint}")


def epoch(text):
    return datetime.fromisoformat(text).timestamp() if text else None


def window(label, used, resets):
    return {"label": label.lower(), "used": max(0, min(100, used)), "resets": resets}


def home(variable, default):
    return Path(os.environ.get(variable) or Path.home() / default)


def claude():
    hint = "Open Claude Code to sign in."
    login = read_login(home("CLAUDE_CONFIG_DIR", ".claude") / ".credentials.json", hint).get("claudeAiOauth")
    if not login:
        raise QuotaError(f"Not signed in with a subscription. {hint}")
    check_expiry(login.get("expiresAt", 0) / 1000, "Use Claude Code once to renew it.")
    answer = request(CLAUDE_URL, login["accessToken"], {"anthropic-beta": "oauth-2025-04-20"})
    windows = []
    for limit in answer.get("limits") or []:
        name = {"session": "session", "weekly_all": "weekly"}.get(limit["kind"])
        model = ((limit.get("scope") or {}).get("model") or {}).get("display_name")
        windows.append(window(name or model or limit["kind"].replace("_", " "),
                              limit["percent"], epoch(limit.get("resets_at"))))
    if not windows:  # answers without the list of limits
        for key, name in (("five_hour", "session"), ("seven_day", "weekly")):
            if answer.get(key):
                windows.append(window(name, answer[key]["utilization"], epoch(answer[key].get("resets_at"))))
    return {"plan": login.get("subscriptionType") or "", "windows": windows}


def token_expiry(token):
    """The expiry date inside a JWT, or None."""
    try:
        part = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))).get("exp")
    except (IndexError, ValueError, AttributeError):
        return None


def codex_windows(limits, prefix=""):
    windows = []
    for key in ("primary_window", "secondary_window"):
        item = (limits or {}).get(key)
        if item:
            hours = round((item.get("limit_window_seconds") or 0) / 3600)
            name = {5: "session", 168: "weekly"}.get(hours, f"{hours}h" if hours else "quota")
            windows.append(window(f"{prefix} {name}".strip(), item["used_percent"], item.get("reset_at")))
    return windows


def codex():
    hint = "Open Codex to sign in."
    login = read_login(home("CODEX_HOME", ".codex") / "auth.json", hint).get("tokens")
    if not login or not login.get("access_token"):
        raise QuotaError(f"Not signed in with ChatGPT. {hint}")
    check_expiry(token_expiry(login["access_token"]), "Open Codex to renew it.")
    account = login.get("account_id")
    answer = request(CODEX_URL, login["access_token"], {"ChatGPT-Account-Id": account} if account else {})
    windows = codex_windows(answer.get("rate_limit"))
    for extra in answer.get("additional_rate_limits") or []:
        windows += codex_windows(extra.get("rate_limit"), extra.get("limit_name") or "extra")
    return {"plan": answer.get("plan_type") or "", "windows": windows}


def gemini():
    hint = "Run gemini to sign in."
    login = read_login(Path.home() / ".gemini/oauth_creds.json", hint)
    check_expiry(login.get("expiry_date", 0) / 1000, "Use gemini once to renew it.")
    token = login["access_token"]
    account = request(GEMINI_URL + "loadCodeAssist", token,
                      body={"metadata": {"ideType": "GEMINI_CLI", "pluginType": "GEMINI"}})
    if not account.get("currentTier") and any(
            tier.get("reasonCode") == "UNSUPPORTED_CLIENT" for tier in account.get("ineligibleTiers") or []):
        raise QuotaError("Google closed Gemini CLI for personal accounts. Use Antigravity instead.")
    project = account.get("cloudaicompanionProject")
    quota = request(GEMINI_URL + "retrieveUserQuota", token, body={"project": project} if project else {})
    tiers = {}
    for bucket in quota.get("buckets") or []:
        model = bucket.get("modelId", "")
        name = "flash lite" if "flash-lite" in model else "flash" if "flash" in model else "pro"
        item = window(name, round((1 - bucket["remainingFraction"]) * 100, 1), epoch(bucket.get("resetTime")))
        if name not in tiers or item["used"] > tiers[name]["used"]:
            tiers[name] = item
    plan = (account.get("paidTier") or account.get("currentTier") or {}).get("name") or ""
    return {"plan": plan, "windows": [tiers[name] for name in ("pro", "flash", "flash lite") if name in tiers]}


def antigravity():
    # Google only allows its login to be used by its own tools, so this asks agy
    agy = shutil.which("agy") or shutil.which("agy", path=str(Path.home() / ".local/bin"))
    if not agy:
        raise QuotaError("Antigravity CLI (agy) is not installed.")
    # Without a display it cannot open a sign-in page by surprise
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
    env.update(BROWSER="false", AGY_CLI_DISABLE_AUTO_UPDATE="true")
    with tempfile.TemporaryDirectory() as folder:
        try:
            run = subprocess.run([agy, "usage", "--json"], capture_output=True, text=True, cwd=folder, env=env,
                                 stdin=subprocess.DEVNULL, timeout=AGY_TIMEOUT)
        except subprocess.TimeoutExpired:
            raise QuotaError("agy took too long to answer.") from None
    if run.returncode:
        raise QuotaError("agy could not read the quota. Run agy login, or update it to 1.5.22 or later.")
    answer = json.loads(run.stdout)
    groups = answer.get("groups") or ((answer.get("command") or {}).get("data") or {}).get("groups") or []
    windows = []
    for group in groups:
        name = group["name"].lower().replace(" models", "").replace(" and ", "/")
        # The five hour limit goes first: it is the one on the bar
        for bucket in sorted(group["buckets"], key=lambda b: b.get("window") != "5h"):
            if bucket.get("remaining_fraction") is not None:
                period = {"weekly": "wk"}.get(bucket.get("window"), bucket.get("window") or "")
                windows.append(window(f"{name} {period}".strip(), round((1 - bucket["remaining_fraction"]) * 100, 1),
                                      epoch(bucket.get("reset_time"))))
    return {"plan": "", "windows": windows}


PROVIDERS = {"claude": claude, "codex": codex, "gemini": gemini, "antigravity": antigravity}


def fetch(name):
    if name not in PROVIDERS:
        return {"error": f"{name} is not supported."}
    try:
        result = PROVIDERS[name]()
        return result if result["windows"] else {"error": "No quota reported."}
    except QuotaError as error:
        return {"error": str(error)}
    except (KeyError, TypeError, ValueError, AttributeError, OSError):
        return {"error": "Unexpected answer. The service may have changed."}
