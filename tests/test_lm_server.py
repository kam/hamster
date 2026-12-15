"""_lm server chain: config, key resolution, fallback to AFM stub, lm.py set/refuse."""
import http.server
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "hooks" / f"{name}.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


class Handler(http.server.BaseHTTPRequestHandler):
    models = ["small-1b", "big-27b"]
    key = None
    calls = []
    noul = None  # decision-model probability; None → /systemone answers 404
    raw = None   # verbatim /systemone body, overrides noul

    def _auth(self):
        if self.key and self.headers.get("Authorization") != f"Bearer {self.key}":
            self.send_response(401); self.end_headers(); return False
        return True

    def do_GET(self):
        if not self._auth():
            return
        body = json.dumps({"data": [{"id": m} for m in self.models]}).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if not self._auth():
            return
        n = int(self.headers.get("Content-Length", 0))
        req = json.loads(self.rfile.read(n))
        Handler.calls.append(req)
        if self.path.endswith("/systemone"):
            if Handler.raw is not None:
                body = Handler.raw.encode()
            elif Handler.noul is None:
                self.send_response(404); self.end_headers(); return
            else:
                body = json.dumps({"model": req["model"], "answers": {"keep": {"type": "noul", "noul": Handler.noul}}}).encode()
            self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
            self.wfile.write(body)
            return
        reply = {"choices": [{"message": {"content": f"<think>hmm</think>```json\nREPLY from {req['model']}\n```"}}]}
        body = json.dumps(reply).encode()
        self.send_response(200); self.send_header("Content-Type", "application/json"); self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


@pytest.fixture
def server():
    srv = http.server.HTTPServer(("127.0.0.1", 0), Handler)
    t = threading.Thread(target=srv.serve_forever, daemon=True); t.start()
    Handler.calls = []; Handler.key = None; Handler.noul = None; Handler.raw = None
    yield f"http://127.0.0.1:{srv.server_port}/v1"
    srv.shutdown()


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("HAMSTER_STATE", str(tmp_path / "state"))
    monkeypatch.setenv("HAMSTER_LM", "0")  # start with everything off; tests opt in
    monkeypatch.delenv("HAMSTER_LM")
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    monkeypatch.setenv("CLAUDE_PLUGIN_ROOT", str(tmp_path / "noplugin"))  # no native binary
    return tmp_path


def write_cfg(tmp, server):
    d = tmp / "state"; d.mkdir(parents=True, exist_ok=True)
    (d / "config.json").write_text(json.dumps({"lm": {"server": server, "afm": True}}))


def test_server_used_with_tiers_and_cleanup(env, server):
    write_cfg(env, {"url": server, "models": {"fast": "small-1b", "quality": "big-27b"},
                    "extra": {"chat_template_kwargs": {"enable_thinking": False}}})
    lm = load("_lm")
    assert lm.backend() == "server"
    assert lm.ask("q", "i", 20, tier="fast") == "REPLY from small-1b"
    assert lm.ask("q", "i", 20, tier="quality") == "REPLY from big-27b"
    assert Handler.calls[0]["chat_template_kwargs"] == {"enable_thinking": False}


DECIDE = {"fast": "small-1b", "quality": "big-27b", "decision": "clef-flash"}


def test_nudge_decision_yes_then_fast_tier_topic(env, server):
    Handler.noul = 0.9
    write_cfg(env, {"url": server, "models": DECIDE})
    lm = load("_lm")
    assert lm.nudge("found the root cause") == "YES: REPLY from small-1b"
    decide, topic = Handler.calls
    assert decide["model"] == "clef-flash" and decide["truncate"] is False
    assert topic["messages"][0]["content"] == lm.TOPIC_INSTRUCTIONS


def test_nudge_decision_no_skips_generation(env, server):
    Handler.noul = 0.1
    write_cfg(env, {"url": server, "models": DECIDE})
    lm = load("_lm")
    assert lm.nudge("ran the tests, all green") == "NO"
    assert len(Handler.calls) == 1


def test_nudge_without_decision_model_asks_once(env, server):
    write_cfg(env, {"url": server, "models": {"fast": "small-1b"}})
    lm = load("_lm")
    assert lm.nudge("text") == "REPLY from small-1b"
    assert [c["messages"][0]["content"] for c in Handler.calls] == [lm.NUDGE_INSTRUCTIONS]


def test_nudge_decision_failure_falls_back_to_generative(env, server):
    Handler.noul = None  # /systemone 404s
    write_cfg(env, {"url": server, "models": DECIDE})
    lm = load("_lm")
    assert lm.nudge("text") == "REPLY from small-1b"
    assert len(Handler.calls) == 2 and Handler.calls[0]["model"] == "clef-flash"
    assert Handler.calls[1]["messages"][0]["content"] == lm.NUDGE_INSTRUCTIONS


@pytest.mark.parametrize("raw", [
    "[1]", '{"answers": [1]}', '{"answers": {"keep": "s"}}', '{"answers": {"keep": {}}}',
    '{"answers": {"keep": {"noul": "0.9"}}}', '{"answers": {"keep": {"noul": true}}}',
    '{"answers": {"keep": {"noul": NaN}}}', '{"answers": {"keep": {"noul": 5}}}', "not json",
])
def test_nudge_malformed_decision_reply_falls_back(env, server, raw):
    Handler.raw = raw
    write_cfg(env, {"url": server, "models": DECIDE})
    lm = load("_lm")
    assert lm.nudge("text") == "REPLY from small-1b"
    assert Handler.calls[-1]["messages"][0]["content"] == lm.NUDGE_INSTRUCTIONS


def test_nudge_threshold_is_inclusive(env, server):
    Handler.noul = 0.4
    write_cfg(env, {"url": server, "models": DECIDE})
    assert load("_lm").nudge("text").startswith("YES")


def test_nudge_spent_budget_returns_none(env, server, monkeypatch):
    Handler.noul = None
    write_cfg(env, {"url": server, "models": DECIDE})
    lm = load("_lm")
    real = lm.server_decide
    monkeypatch.setattr(lm, "server_decide", lambda *a: (time.sleep(1.2), real(*a))[1])
    assert lm.nudge("text", timeout=2) is None  # no second full budget for the fallback


def test_nudge_cli_exit_3_without_a_model(env):
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "summarize.py"), "nudge"], input="text",
                       capture_output=True, text=True, env=os.environ)
    assert r.returncode == 3


def test_key_from_file_ref(env, server, tmp_path):
    Handler.key = "sekrit"
    (tmp_path / "s.json").write_text(json.dumps({"auth": {"api_key": "sekrit"}}))
    write_cfg(env, {"url": server, "models": {"quality": "big-27b"},
                    "api_key_file": f"{tmp_path}/s.json#auth.api_key"})
    lm = load("_lm")
    assert lm.ask("q", "i", 20) == "REPLY from big-27b"
    cfg_text = (env / "state" / "config.json").read_text()
    assert "sekrit" not in cfg_text


def test_server_down_falls_to_afm_stub(env, tmp_path):
    stub = tmp_path / "hamster-lm"
    stub.write_text('#!/bin/sh\n[ "$1" = "--check" ] && { echo available; exit 0; }\ncat >/dev/null; echo AFM\n')
    stub.chmod(0o755)
    os.environ["HAMSTER_LM"] = str(stub)
    write_cfg(env, {"url": "http://127.0.0.1:9/v1", "models": {"quality": "x"}})
    lm = load("_lm")
    assert lm.backend() == "afm"
    assert lm.ask("q", "i", 20) == "AFM"
    del os.environ["HAMSTER_LM"]


def test_nothing_available(env):
    lm = load("_lm")
    assert lm.backend() is None and lm.ask("q") is None


def test_lm_cli_set_refuses_unserved_model_and_saves_good(env, server):
    cli = [sys.executable, str(ROOT / "scripts" / "lm.py")]
    r = subprocess.run([*cli, "set", "--url", server, "--fast", "nope"], capture_output=True, text=True, env=os.environ)
    assert r.returncode == 1 and "not served" in r.stdout
    r = subprocess.run([*cli, "set", "--url", server, "--fast", "small-1b", "--quality", "big-27b"],
                       capture_output=True, text=True, env=os.environ)
    assert r.returncode == 0, r.stdout
    cfg = json.loads((env / "state" / "config.json").read_text())
    assert cfg["lm"]["server"]["models"] == {"fast": "small-1b", "quality": "big-27b"}
    r = subprocess.run([*cli, "clear"], capture_output=True, text=True, env=os.environ)
    assert "server" not in json.loads((env / "state" / "config.json").read_text())["lm"]


def test_one_bad_reply_does_not_mark_server_down(env, server):
    class Flaky(Handler):
        n = 0
        def do_POST(self):
            Flaky.n += 1
            if Flaky.n == 1:
                self.send_response(500); self.end_headers(); return
            Handler.do_POST(self)
    srv = http.server.HTTPServer(("127.0.0.1", 0), Flaky)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/v1"
    write_cfg(env, {"url": url, "models": {"quality": "big-27b"}})
    lm = load("_lm")
    assert lm.ask("q", "i", 20) == "REPLY from big-27b"  # retried once, succeeded
    assert lm._check_cache()["server"]["ok"] is True
    srv.shutdown()


def test_hook_timeout_is_a_budget_for_the_whole_ask(env, monkeypatch):
    """Retry and on-device fallback share the caller's seconds; they do not each get their own."""
    lm = load("_lm")
    write_cfg(env, {"url": "http://127.0.0.1:9/v1", "models": {"quality": "x"}})
    clock = [100.0]
    given = []

    def slow_http(url, key, body=None, timeout=None):
        given.append(timeout)
        clock[0] += timeout  # every call burns all the time it was allowed
        raise OSError("no reply")

    monkeypatch.setattr(lm.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(lm.time, "sleep", lambda s: clock.__setitem__(0, clock[0] + s))
    monkeypatch.setattr(lm, "_http", slow_http)
    monkeypatch.setattr(lm, "server_ok", lambda server: True)
    monkeypatch.setattr(lm, "server_models", lambda url, key=None, timeout=4: ["x"])
    monkeypatch.setattr(lm, "afm_available", lambda: True)
    monkeypatch.setattr(lm, "afm_ask", lambda *a: given.append(("afm", a[-1])))
    assert lm.ask("q", "i", 20, timeout=8) is None
    assert given == [8]  # one attempt used the budget: no retry, no fallback
    given.clear()
    assert lm.server_ask({"url": "http://127.0.0.1:9/v1", "models": {"quality": "x"}}, "q", "i", 20, "quality") is None
    assert given == [lm.TIMEOUT, lm.TIMEOUT]  # CLI path unchanged: full timeout per attempt


def test_hook_timeout_is_passed_and_snapshot_survives_slow_server(env, tmp_path):
    """A server that never answers must not cost the pre-compaction snapshot."""
    import socket
    sock = socket.socket(); sock.bind(("127.0.0.1", 0)); sock.listen(1)  # accepts, never replies
    url = f"http://127.0.0.1:{sock.getsockname()[1]}/v1"
    (env / "state").mkdir(parents=True, exist_ok=True)
    (env / "state" / "lm-check.json").write_text(json.dumps({"server": {"url": url, "ok": True, "ts": time.time()}}))
    write_cfg(env, {"url": url, "models": {"quality": "x"}})
    lm = load("_lm")
    t0 = time.time()
    assert lm.ask("q", "i", 20, timeout=1) is None
    assert time.time() - t0 < 6  # 2 attempts x 1 s + one 1.5 s sleep, not TIMEOUT
    repo = tmp_path / "repo"; repo.mkdir()
    subprocess.run(["git", "init", "-q", "-b", "b"], cwd=repo, check=True)
    tr = tmp_path / "t.jsonl"  # one prompt, so the summary call really runs against the silent socket
    tr.write_text(json.dumps({"type": "user", "message": {"role": "user", "content": "build the thing"}}) + "\n")
    os.environ["HANDOFF_SUMMARY_TIMEOUT"] = "1"
    t0 = time.time()
    r = subprocess.run([sys.executable, str(ROOT / "hooks" / "handoff-precompact.py")],
                       input=json.dumps({"cwd": str(repo), "transcript_path": str(tr), "trigger": "auto"}),
                       capture_output=True, text=True, env=os.environ, timeout=25)
    del os.environ["HANDOFF_SUMMARY_TIMEOUT"]
    assert r.returncode == 0
    assert time.time() - t0 < 15  # 1 s chat budget + one 4 s down-probe, well inside the 30 s hook
    assert list((repo / ".claude" / "handoffs").glob("*auto-snapshot.md"))
    sock.close()
