"""No test touches the network, your logins or the real Waybar."""
import base64
import http.server
import importlib.util
import io
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from contextlib import redirect_stdout
from importlib.machinery import SourceFileLoader
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parent.parent / "bin/ascii-quota"
sys.dont_write_bytecode = True
loader = SourceFileLoader("ascii_quota", str(SCRIPT))
app = importlib.util.module_from_spec(importlib.util.spec_from_loader("ascii_quota", loader))
loader.exec_module(app)
providers = app.providers

LATER = 4070908800  # 2099


def quota(used, resets=LATER):
    return {"plan": "pro", "windows": [{"label": "session", "used": used, "resets": resets},
                                       {"label": "weekly", "used": 95, "resets": LATER}]}


class Home(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)

    def patch(self, *args, **kwargs):
        patcher = mock.patch.object(*args, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()


class App(Home):
    def setUp(self):
        super().setUp()
        self.config = self.home / "config.json"
        self.cache = self.home / "cache/state.json"
        self.patch(app, "CONFIG", self.config)
        self.patch(app, "CACHE", self.cache)
        self.patch(app, "notify_waybar")
        self.font = self.patch(app, "has_icon_font", return_value=False)
        self.answers = {"claude": quota(4), "codex": {"error": "Login expired."}}
        self.fetch = self.patch(providers, "fetch", side_effect=lambda name: dict(self.answers[name]))
        self.configure()

    def configure(self, **extra):
        self.config.write_text(json.dumps({
            "providers": [{"id": "claude", "label": "CL"}, {"id": "codex", "label": "CX"}], **extra}))

    def run_it(self, *args):
        output = io.StringIO()
        with mock.patch.object(sys, "argv", ["ascii-quota", *args]), redirect_stdout(output):
            app.main()
        return json.loads(output.getvalue())

    def test_bar(self):
        bar = self.run_it("waybar")
        self.assertEqual(bar["text"], "[ CL 4% | <span alpha='45%'>CX --</span> ]")
        self.assertEqual(bar["class"], "normal")

    def test_icons_replace_labels(self):
        self.font.return_value = True
        self.assertIn("<span font='ASCII Quota Icons 11'>\ue900</span> 4%", self.run_it("waybar")["text"])

    def test_highest_and_remaining(self):
        self.configure(bar_window="highest", show="remaining")
        bar = self.run_it("waybar")
        self.assertEqual(bar["text"], "[ CL 5% | <span alpha='45%'>CX --</span> ]")
        self.assertEqual(bar["class"], "critical")

    def test_cache_is_reused_until_forced(self):
        self.run_it("waybar")
        self.run_it("waybar")
        self.assertEqual(self.fetch.call_count, 2)
        self.run_it("refresh", "--force")
        self.assertEqual(self.fetch.call_count, 4)

    def test_failure_keeps_last_numbers(self):
        self.run_it("refresh")
        self.answers = {"claude": {"error": "Could not connect."}, "codex": quota(10)}
        state = self.run_it("refresh", "--force")
        self.assertEqual(state["providers"][0]["windows"][0]["used"], 4)
        self.assertEqual(state["providers"][0]["error"], "Could not connect.")
        self.assertIsNone(state["providers"][1]["error"])
        self.assertEqual(self.run_it("waybar")["text"], "[ CL 4%! | CX 10% ]")

    def test_finished_period_has_no_number(self):
        self.answers = {"claude": quota(80, 1577836800), "codex": quota(10)}
        self.assertEqual(self.run_it("waybar")["text"], "[ <span alpha='45%'>CL --</span> | CX 10% ]")

    def test_cache_is_private(self):
        self.run_it("refresh")
        self.assertEqual(self.cache.stat().st_mode & 0o777, 0o600)

    def test_editing(self):
        self.run_it("move", "codex", "up")
        self.run_it("disable", "claude")
        self.run_it("show", "remaining")
        saved = json.loads(self.config.read_text())
        self.assertEqual([p["id"] for p in saved["providers"]], ["codex", "claude"])
        self.assertFalse(saved["providers"][1]["enabled"])
        self.assertEqual(saved["show"], "remaining")

    def test_broken_config_is_reported_and_kept(self):
        self.config.write_text("{ nope")
        self.assertEqual(self.run_it("waybar")["class"], "critical")
        self.assertIn("fatal", self.run_it("state"))
        self.assertEqual(self.config.read_text(), "{ nope")


class Providers(Home):
    def setUp(self):
        super().setUp()
        self.patch(providers.Path, "home", return_value=self.home)
        environ = mock.patch.dict(os.environ)
        environ.start()
        self.addCleanup(environ.stop)
        for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
            os.environ.pop(name, None)
        self.request = self.patch(providers, "request")

    def login(self, path, data):
        file = self.home / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(data))

    def claude_login(self, hours=1):
        self.login(".claude/.credentials.json", {"claudeAiOauth": {
            "accessToken": "secret", "expiresAt": (time.time() + hours * 3600) * 1000, "subscriptionType": "team"}})

    def codex_login(self, hours=1):
        body = base64.urlsafe_b64encode(json.dumps({"exp": time.time() + hours * 3600}).encode()).decode().rstrip("=")
        self.login(".codex/auth.json", {"tokens": {"access_token": f"a.{body}.c", "account_id": "id"}})

    def summary(self, name):
        result = providers.fetch(name)
        self.assertNotIn("error", result)
        return [(w["label"], w["used"]) for w in result["windows"]]

    def test_claude(self):
        self.claude_login()
        reset = "2099-01-01T00:00:00+00:00"
        self.request.return_value = {"limits": [
            {"kind": "session", "percent": 5, "resets_at": reset, "scope": None},
            {"kind": "weekly_all", "percent": 1, "resets_at": reset, "scope": None},
            {"kind": "weekly_scoped", "percent": 0, "resets_at": None, "scope": {"model": {"display_name": "Fable"}}}]}
        self.assertEqual(self.summary("claude"), [("session", 5), ("weekly", 1), ("fable", 0)])
        self.assertEqual(providers.fetch("claude")["windows"][0]["resets"], LATER)

    def test_claude_without_limits(self):
        self.claude_login()
        self.request.return_value = {"five_hour": {"utilization": 5.0, "resets_at": None}, "seven_day": None}
        self.assertEqual(self.summary("claude"), [("session", 5)])

    def test_codex(self):
        self.codex_login()
        self.request.return_value = {"plan_type": "plus", "rate_limit": {
            "primary_window": {"used_percent": 22, "reset_at": LATER, "limit_window_seconds": 18000},
            "secondary_window": {"used_percent": 43, "reset_at": LATER, "limit_window_seconds": 604800}}}
        self.assertEqual(self.summary("codex"), [("session", 22), ("weekly", 43)])

    def test_gemini_shows_the_most_used_model_of_each_kind(self):
        self.login(".gemini/oauth_creds.json", {"access_token": "secret", "expiry_date": LATER * 1000})
        self.request.side_effect = [{"currentTier": {"name": "Standard"}}, {"buckets": [
            {"modelId": "gemini-x-flash", "remainingFraction": 0.9},
            {"modelId": "gemini-x-pro", "remainingFraction": 0.8},
            {"modelId": "gemini-y-pro", "remainingFraction": 0.4}]}]
        self.assertEqual(self.summary("gemini"), [("pro", 60), ("flash", 10)])

    def test_gemini_closed_for_personal_accounts(self):
        self.login(".gemini/oauth_creds.json", {"access_token": "secret", "expiry_date": LATER * 1000})
        self.request.return_value = {"ineligibleTiers": [{"reasonCode": "UNSUPPORTED_CLIENT"}]}
        self.assertIn("Antigravity", providers.fetch("gemini")["error"])

    def test_antigravity(self):
        report = {"command": {"data": {"groups": [{"name": "Claude and GPT models", "buckets": [
            {"window": "weekly", "remaining_fraction": 0.89, "reset_time": "2099-01-01T00:00:00Z"},
            {"window": "5h", "remaining_fraction": 1.0}]}]}}}
        agy = self.home / "agy"
        agy.write_text(f"#!/bin/sh\necho '{json.dumps(report)}'\n")
        agy.chmod(0o755)
        os.environ["PATH"] = f"{self.home}:{os.environ['PATH']}"
        self.assertEqual(self.summary("antigravity"), [("claude/gpt 5h", 0), ("claude/gpt wk", 11)])

    def test_expired_logins_are_never_sent(self):
        self.claude_login(hours=-1)
        self.codex_login(hours=-1)
        for name in ("claude", "codex"):
            self.assertIn("Login expired", providers.fetch(name)["error"])
        self.request.assert_not_called()

    def test_missing_login_and_changed_answer(self):
        self.assertIn("Not signed in", providers.fetch("claude")["error"])
        self.claude_login()
        self.request.return_value = {"limits": [{"new": "format"}]}
        self.assertIn("Unexpected answer", providers.fetch("claude")["error"])


class Redirects(unittest.TestCase):
    def test_token_does_not_follow_a_redirect(self):
        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.end_headers()

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        with self.assertRaises(providers.QuotaError):
            providers.request(f"http://127.0.0.1:{server.server_port}/start", "secret")
        self.assertEqual(seen, ["/start"])


if __name__ == "__main__":
    unittest.main()
