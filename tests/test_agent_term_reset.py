"""agent-term auto-reset (hooks/agent-term-reset.py): moved from dev-lead."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

HOOKS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks")


def run(script, payload, env=None, raw=None):
    """Run a hook with a clean env: no live agent-term, dev-lead or hamster state."""
    e = {k: v for k, v in os.environ.items()
         if not k.startswith(("DEV_LEAD_", "AGENT_TERM_", "HAMSTER_"))
         and k not in ("CLAUDE_HOME", "CLAUDE_CONFIG_DIR", "CLAUDE_PROJECT_DIR")}
    e["HAMSTER_STATE"] = tempfile.mkdtemp(prefix="hamster-state-")
    e["CLAUDE_HOME"] = tempfile.mkdtemp(prefix="hamster-home-")
    e.update(env or {})
    data = raw if raw is not None else json.dumps(payload)
    r = subprocess.run([sys.executable, script], input=data, capture_output=True,
                       text=True, env=e, timeout=30)
    return r.returncode, r.stdout, r.stderr


class Repo:
    def __init__(self, branch="feature/x"):
        self.dir = tempfile.mkdtemp(prefix="hamster-reset-")
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        with open(os.path.join(self.dir, "a.txt"), "w") as fh:
            fh.write("a\n")
        self.git("add", "a.txt")
        self.git("commit", "-q", "-m", "init")
        if branch != "main":
            self.git("checkout", "-q", "-b", branch)

    def git(self, *args):
        return subprocess.run(["git", "-C", self.dir] + list(args),
                              capture_output=True, text=True, check=True).stdout


def add_file(repo, rel):
    path = os.path.join(repo.dir, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write("{}\n")
    repo.git("add", rel)
    repo.git("commit", "-q", "-m", f"add {rel}")
    return path


def load_hook(path, name):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


AGENT_TERM_RESET = os.path.join(HOOKS, "agent-term-reset.py")
FAKE_AGENT_TERM = """#!/bin/sh
echo "$*" >> "$FAKE_AT_LOG"
case "$*" in
  *--probe*) exit "${FAKE_AT_PROBE_RC:-0}" ;;
  *) exit "${FAKE_AT_INJECT_RC:-0}" ;;
esac
"""


class AgentTermAutoReset(unittest.TestCase):
    """Ported from dev-lead 0.38.3 (reviewed r2 APPROVED) when the reset moved to
    hamster 0.14.0."""

    def setUp(self):
        self.repo = Repo(branch="main")
        os.makedirs(os.path.join(self.repo.dir, ".claude", "handoffs"))
        bin_dir = tempfile.mkdtemp(prefix="dev-lead-fake-at-")
        fake = os.path.join(bin_dir, "agent-term")
        with open(fake, "w") as fh:
            fh.write(FAKE_AGENT_TERM)
        os.chmod(fake, 0o755)
        self.log = os.path.join(bin_dir, "calls.log")
        self.due = tempfile.mkdtemp(prefix="dev-lead-due-")
        # The test runner stands in for the Claude process (nearest ancestor
        # with a roster file), so a real session's background commands, when
        # the suite runs inside Claude Code, never leak into these cases.
        home = tempfile.mkdtemp(prefix="hamster-home-")
        self.addCleanup(shutil.rmtree, home, True)
        os.makedirs(os.path.join(home, "sessions"))
        with open(os.path.join(home, "sessions", f"{os.getpid()}.json"), "w") as fh:
            fh.write("{}")
        self.env = {"PATH": bin_dir + os.pathsep + os.environ["PATH"],
                    "AGENT_TERM_SESSION": "0123456789abcdef", "CLAUDE_HOME": home,
                    "FAKE_AT_LOG": self.log, "HAMSTER_HANDOFF_DUE_DIR": self.due,
                    "HAMSTER_RESET_NEXT": "/next-task"}

    def post(self, cmd, cwd=None):
        return {"hook_event_name": "PostToolUse", "tool_name": "Bash",
                "session_id": "s1", "cwd": cwd or self.repo.dir,
                "tool_input": {"command": cmd}}

    def stop(self, active=False):
        return run(AGENT_TERM_RESET, {"hook_event_name": "Stop", "session_id": "s1",
                                      "cwd": self.repo.dir, "stop_hook_active": active},
                   env=self.env)

    def merge(self, branch="feature/a", ff=False):
        self.repo.git("checkout", "-q", "-b", branch)
        add_file(self.repo, branch.replace("/", "-") + ".txt")
        self.repo.git("checkout", "-q", "main")
        flags = ["--ff-only"] if ff else ["--no-ff", "-m", f"Merge {branch}"]
        self.repo.git("merge", "-q", *flags, branch)
        return run(AGENT_TERM_RESET, self.post(f"git merge {' '.join(flags)} {branch}"),
                   env=self.env)

    def sha(self):
        return self.repo.git("rev-parse", "HEAD").strip()

    def calls(self):
        if not os.path.exists(self.log):
            return []
        with open(self.log) as fh:
            return fh.read().splitlines()

    def injected(self):
        return [c for c in self.calls() if "--probe" not in c]

    def record_path(self):
        return os.path.join(self.due, "s1.json")

    def write_handoff(self, text, name="h.md"):
        with open(os.path.join(self.repo.dir, ".claude", "handoffs", name), "w") as fh:
            fh.write(text)

    def test_armed_merge_asks_for_handoff_and_records_reset(self):
        rc, _, err = self.merge()
        self.assertEqual(rc, 2, err)
        self.assertIn("agent-term types `/clear` and then `/next-task`", err)
        self.assertIn(self.sha()[:7], err)
        with open(self.record_path()) as fh:
            self.assertTrue(json.load(fh)["reset"])
        self.assertEqual(self.calls(), ["inject --probe --claude-session s1 /clear /next-task"])

    def test_fast_forward_counts(self):
        rc, _, err = self.merge(ff=True)
        self.assertEqual(rc, 2, err)

    def test_same_merge_reported_once(self):
        self.merge()
        rc, _, _ = run(AGENT_TERM_RESET, self.post("git merge feature/a"), env=self.env)
        self.assertEqual(rc, 0)

    def test_outside_agent_term_silent_and_never_probes(self):
        del self.env["AGENT_TERM_SESSION"]
        rc, _, err = self.merge()
        self.assertEqual((rc, err), (0, ""))
        self.assertEqual(self.calls(), [])
        self.assertFalse(os.path.exists(self.record_path()))
        rc, _, _ = self.stop()
        self.assertEqual(rc, 0)

    def test_probe_refused_is_silent(self):
        self.env["FAKE_AT_PROBE_RC"] = "3"
        rc, _, err = self.merge()
        self.assertEqual((rc, err), (0, ""))
        self.assertFalse(os.path.exists(self.record_path()))

    def test_repo_without_handoffs_is_silent(self):
        shutil.rmtree(os.path.join(self.repo.dir, ".claude"))
        rc, _, _ = self.merge()
        self.assertEqual(rc, 0)
        self.assertEqual(self.injected(), [])
        self.assertFalse(os.path.exists(self.record_path()))

    def test_non_merge_commands_and_remote_sync_silent(self):
        self.merge()
        for cmd in ("git branch --merged main", "git log --merges -3"):
            rc, _, err = run(AGENT_TERM_RESET, self.post(cmd), env=self.env)
            self.assertEqual(rc, 0, f"{cmd}\n{err}")
        other = Repo(branch="main")
        other.git("remote", "add", "origin", self.repo.dir)
        other.git("fetch", "-q", "origin")
        other.git("merge", "-q", "--no-ff", "-m", "sync", "--allow-unrelated-histories",
                  "origin/main")
        rc, _, _ = run(AGENT_TERM_RESET, self.post("git merge origin/main", other.dir),
                       env=self.env)
        self.assertEqual(rc, 0)

    def test_stop_with_handoff_naming_merge_queues_reset(self):
        self.merge()
        self.write_handoff(f"Current state: merged {self.sha()[:7]}, pushed\n")
        rc, _, err = self.stop()
        self.assertEqual(rc, 0, err)
        self.assertIn("inject --claude-session s1 /clear /next-task", self.calls())
        self.assertFalse(os.path.exists(self.record_path()))

    def test_handoff_without_sha_blocks_once_never_resets(self):
        self.merge()
        self.write_handoff("Current state: merged something\n")
        rc, _, err = self.stop()
        self.assertEqual(rc, 2)
        self.assertIn("names it", err)
        rc, _, _ = self.stop(active=True)
        self.assertEqual(rc, 0)
        self.assertEqual(self.injected(), [])

    def test_handoff_written_after_block_queues_on_retry(self):
        self.merge()
        self.assertEqual(self.stop()[0], 2)
        self.write_handoff(f"merged {self.sha()[:7]}\n")
        rc, _, err = self.stop(active=True)
        self.assertEqual(rc, 0, err)
        self.assertEqual(len(self.injected()), 1)

    def test_snapshot_naming_merge_is_not_a_handoff(self):
        self.merge()
        self.write_handoff(f"---\nstatus: auto-snapshot\n---\nmerged {self.sha()[:7]}\n", "snap.md")
        self.assertEqual(self.stop()[0], 2)
        self.assertEqual(self.injected(), [])

    def test_inject_refused_asks_user_once(self):
        self.merge()
        self.write_handoff(f"merged {self.sha()[:7]}\n")
        self.env["FAKE_AT_INJECT_RC"] = "3"
        rc, _, err = self.stop()
        self.assertEqual(rc, 2)
        self.assertIn("`/clear` and then `/next-task`", err)
        self.assertEqual(self.stop()[0], 0)

    def test_legacy_nag_record_is_dropped_silently(self):
        with open(self.record_path(), "w") as fh:
            json.dump({"sha": "abc", "top": self.repo.dir, "ts": 0}, fh)
        self.assertEqual(self.stop()[0], 0)
        self.assertFalse(os.path.exists(self.record_path()))

    def test_sibling_merge_via_cd_resets_from_session_handoff(self):
        sib = Repo(branch="main")
        sib.git("checkout", "-q", "-b", "feature/s")
        add_file(sib, "s.txt")
        sib.git("checkout", "-q", "main")
        sib.git("merge", "-q", "--no-ff", "-m", "Merge s", "feature/s")
        rc, _, err = run(AGENT_TERM_RESET,
                         self.post(f"cd {sib.dir} && git merge --no-ff feature/s"), env=self.env)
        self.assertEqual(rc, 2, err)
        with open(self.record_path()) as fh:
            rec = json.load(fh)
        self.assertEqual(os.path.realpath(rec["top"]), os.path.realpath(self.repo.dir))

    # Ported from the pre-0.38.0 AutoResetUnderAgentTerm / HandoffAtEveryMerge
    # suites (review 2026-12-18 M1): the restored code carries their fixes.

    def record(self):
        with open(self.record_path()) as fh:
            return json.load(fh)

    def sibling_merge(self, cmd_for, handoffs=False, old=False, parent=None):
        sib = Repo(branch="main")
        if parent:
            dest = os.path.join(parent, "sib")
            os.rename(sib.dir, dest)
            sib.dir = dest
        if handoffs:
            os.makedirs(os.path.join(sib.dir, ".claude", "handoffs"))
        sib.git("checkout", "-q", "-b", "feature/s")
        add_file(sib, "s.txt")
        sib.git("checkout", "-q", "main")
        env = {**os.environ, "GIT_COMMITTER_DATE": "2020-01-01T00:00:00Z"} if old else None
        subprocess.run(["git", "-C", sib.dir, "merge", "-q", "--no-ff", "feature/s",
                        "-m", "Merge s"], check=True, capture_output=True, env=env)
        sha = sib.git("rev-parse", "HEAD").strip()
        rc, _, err = run(AGENT_TERM_RESET, self.post(cmd_for(sib.dir)), env=self.env)
        return sib, sha, rc, err

    def test_unarmed_tab_probes_but_touches_no_repo(self):
        self.env["FAKE_AT_PROBE_RC"] = "3"
        self.merge()
        gitdir = self.repo.git("rev-parse", "--absolute-git-dir").strip()
        self.assertFalse(os.path.exists(os.path.join(gitdir, "hamster-agent-term-reset")))
        del self.env["FAKE_AT_PROBE_RC"]
        rc, _, _ = run(AGENT_TERM_RESET, self.post("git merge feature/a"), env=self.env)
        self.assertEqual(rc, 2, "re-armed tab still sees the unreported merge")

    def test_git_dash_c_sibling_merge_is_seen(self):
        _, sha, rc, err = self.sibling_merge(
            lambda d: f"git -C '{d}' merge --no-ff feature/s -m 'Merge s'")
        self.assertEqual(rc, 2, err)
        self.assertEqual(self.record()["sha"], sha)

    def test_git_options_before_dash_c(self):
        _, sha, rc, err = self.sibling_merge(
            lambda d: f"git --no-pager -c core.pager=cat -C {d} merge --no-ff feature/s")
        self.assertEqual(rc, 2, err)
        self.assertEqual(self.record()["sha"], sha)

    def test_chained_relative_cd_resolves_from_previous_cd(self):
        parent = tempfile.mkdtemp(prefix="dev-lead-parent-")
        _, sha, rc, err = self.sibling_merge(
            lambda d: f"cd {parent} && cd sib && git merge --no-ff feature/s", parent=parent)
        self.assertEqual(rc, 2, err)
        self.assertEqual(self.record()["sha"], sha)

    def test_old_sibling_merge_named_by_grep_is_silent(self):
        _, _, rc, err = self.sibling_merge(
            lambda d: f"cd {d} && git log --oneline | grep -i merge", old=True)
        self.assertEqual(rc, 0, err)
        self.assertFalse(os.path.exists(self.record_path()))

    def test_sibling_with_handoffs_still_owes_session_handoff(self):
        _, _, rc, err = self.sibling_merge(
            lambda d: f"cd {d} && git merge --no-ff feature/s", handoffs=True)
        self.assertEqual(rc, 2, err)
        self.assertEqual(os.path.realpath(self.record()["top"]), os.path.realpath(self.repo.dir))

    def test_sibling_handoffs_used_when_session_keeps_none(self):
        shutil.rmtree(os.path.join(self.repo.dir, ".claude"))
        sib, _, rc, err = self.sibling_merge(
            lambda d: f"cd {d} && git merge --no-ff feature/s", handoffs=True)
        self.assertEqual(rc, 2, err)
        self.assertEqual(os.path.realpath(self.record()["top"]), os.path.realpath(sib.dir))

    def test_project_dir_owes_handoff_when_cwd_has_none(self):
        sib = Repo(branch="main")
        self.env["CLAUDE_PROJECT_DIR"] = self.repo.dir
        sib.git("checkout", "-q", "-b", "feature/s")
        add_file(sib, "s.txt")
        sib.git("checkout", "-q", "main")
        sib.git("merge", "-q", "--ff-only", "feature/s")
        rc, _, err = run(AGENT_TERM_RESET, self.post("git merge --ff-only feature/s", sib.dir),
                         env=self.env)
        self.assertEqual(rc, 2, err)
        self.assertEqual(os.path.realpath(self.record()["top"]), os.path.realpath(self.repo.dir))

    def test_sibling_merge_reports_once(self):
        cmd = lambda d: f"cd {d} && git merge --no-ff feature/s"
        sib, _, rc, _ = self.sibling_merge(cmd)
        self.assertEqual(rc, 2)
        os.remove(self.record_path())
        rc, _, err = run(AGENT_TERM_RESET, self.post(cmd(sib.dir)), env=self.env)
        self.assertEqual(rc, 0, err)

    def test_merge_in_a_scratch_clone_is_no_boundary(self):
        """context-map t-8 (2026-11-30): a /tmp dry run queued a /clear mid-task."""
        parent = tempfile.mkdtemp(prefix="dev-lead-scratch-")
        self.env["HAMSTER_SCRATCH_DIRS"] = os.pathsep.join(["/nonexistent", parent])
        for cmd in (lambda d: f"cd {d} && git merge --no-ff feature/s",
                    lambda d: f"git -C '{d}' merge --no-ff feature/s -m 'Merge s'"):
            with self.subTest(cmd=cmd("D")):
                shutil.rmtree(os.path.join(parent, "sib"), ignore_errors=True)
                _, _, rc, err = self.sibling_merge(cmd, parent=parent)
                self.assertEqual(rc, 0, err)
                self.assertFalse(os.path.exists(self.record_path()))

    def test_scratch_roots_default_and_ignored_entries(self):
        from unittest import mock
        env = {k: v for k, v in os.environ.items()
               if k not in ("HAMSTER_SCRATCH_DIRS", "DEV_LEAD_SCRATCH_DIRS")}
        with mock.patch.dict(os.environ, env, clear=True):
            mod = load_hook(AGENT_TERM_RESET, "agent_term_reset_scratch")
            self.assertTrue(mod.is_scratch("/tmp/x/clone"))
            self.assertTrue(mod.is_scratch(os.path.realpath("/tmp") + "/clone"))
            self.assertFalse(mod.is_scratch("/tmpfoo/clone"))
            self.assertTrue(mod.is_scratch(os.path.join(tempfile.gettempdir(), "clone")))
        with mock.patch.dict(os.environ, {"HAMSTER_SCRATCH_DIRS":
                                          os.pathsep.join(["sub", ".", "/", "/tmp"])}):
            mod = load_hook(AGENT_TERM_RESET, "agent_term_reset_scratch2")
            self.assertEqual(mod.scratch_roots(), [os.path.realpath("/tmp")])
        legacy = {k: v for k, v in os.environ.items() if k != "HAMSTER_SCRATCH_DIRS"}
        legacy["DEV_LEAD_SCRATCH_DIRS"] = "/tmp"
        with mock.patch.dict(os.environ, legacy, clear=True):
            mod = load_hook(AGENT_TERM_RESET, "agent_term_reset_scratch3")
            self.assertEqual(mod.scratch_roots(), [os.path.realpath("/tmp")])

    def test_missing_cd_target_falls_back_to_cwd(self):
        self.assertEqual(self.merge()[0], 2)
        os.remove(self.record_path())
        rc, _, err = run(AGENT_TERM_RESET, self.post("cd /nonexistent-dir && git merge x"),
                         env=self.env)
        self.assertEqual(rc, 0, err)

    def pulled_pr_merge_tip(self):
        self.repo.git("checkout", "-q", "-b", "pr")
        add_file(self.repo, "pr.txt")
        self.repo.git("checkout", "-q", "main")
        self.repo.git("checkout", "-q", "-b", "upstream")
        self.repo.git("merge", "-q", "--no-ff", "pr", "-m", "Merge pull request #1")
        self.repo.git("checkout", "-q", "main")
        self.repo.git("remote", "add", "origin", self.repo.dir)
        self.repo.git("pull", "-q", "--ff-only", "origin", "upstream")

    def test_stale_branch_listing_on_pulled_merge_is_silent(self):
        self.pulled_pr_merge_tip()
        for cmd in ("git branch --merged main", "git log --merges -3", "git merge --abort"):
            rc, _, err = run(AGENT_TERM_RESET, self.post(cmd), env=self.env)
            self.assertEqual(rc, 0, f"{cmd}\n{err}")
        self.assertFalse(os.path.exists(self.record_path()))

    def test_gh_pr_merge_pull_counts(self):
        self.pulled_pr_merge_tip()
        rc, _, err = run(AGENT_TERM_RESET, self.post("gh pr merge 1 --merge && git pull"),
                         env=self.env)
        self.assertEqual(rc, 2, err)

    def test_conflicted_merge_on_pulled_merge_is_silent(self):
        self.pulled_pr_merge_tip()
        self.repo.git("checkout", "-q", "-b", "feature/c", "HEAD~1")
        with open(os.path.join(self.repo.dir, "a.txt"), "w") as fh:
            fh.write("branch\n")
        self.repo.git("commit", "-qam", "c")
        self.repo.git("checkout", "-q", "main")
        with open(os.path.join(self.repo.dir, "a.txt"), "w") as fh:
            fh.write("main\n")
        self.repo.git("commit", "-qam", "m")
        r = subprocess.run(["git", "-C", self.repo.dir, "merge", "-q", "feature/c"],
                           capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0, "setup: the merge must conflict")
        rc, _, err = run(AGENT_TERM_RESET, self.post("git merge feature/c"), env=self.env)
        self.assertEqual(rc, 0, err)

    def test_stale_handoff_naming_merge_gets_no_reset(self):
        self.merge()
        self.write_handoff(f"merged {self.sha()[:7]}\n")
        old = self.record()["ts"] - 60
        os.utime(os.path.join(self.repo.dir, ".claude", "handoffs", "h.md"), (old, old))
        self.assertEqual(self.stop()[0], 2)
        self.assertEqual(self.injected(), [])

    def test_stop_passes_when_hook_already_active(self):
        self.merge()
        self.assertEqual(self.stop(active=True)[0], 0)
        self.assertFalse(os.path.exists(self.record_path()))

    def test_unreadable_handoff_is_skipped(self):
        self.merge()
        self.write_handoff(f"merged {self.sha()[:7]}\n")
        os.makedirs(os.path.join(self.repo.dir, ".claude", "handoffs", "zz.md"))
        rc, _, err = self.stop()
        self.assertEqual(rc, 0, err)
        self.assertEqual(len(self.injected()), 1)

    def test_corrupt_due_record_is_dropped(self):
        with open(self.record_path(), "w") as fh:
            fh.write("{not json")
        self.assertEqual(self.stop()[0], 0)
        self.assertFalse(os.path.exists(self.record_path()))

    def test_snapshot_status_variants(self):
        mod = load_hook(AGENT_TERM_RESET, "agent_term_reset_snap")
        for status in ('status: auto-snapshot', 'status: "auto-snapshot"',
                       "status:  'auto-snapshot'  ", "status:auto-snapshot",
                       "status:\tauto-snapshot", "status: auto-snapshot # pre-compact"):
            self.assertTrue(mod.is_snapshot(f"---\n{status}\n---\nx\n"), status)
        self.assertTrue(mod.is_snapshot("---\r\nstatus: auto-snapshot\r\n---\r\nx\r\n"))
        self.assertTrue(mod.is_snapshot("﻿---\nstatus: auto-snapshot\n---\n"))
        for text in ("---\nstatus: active\n---\nauto-snapshot\n", "status: auto-snapshot\n",
                     "---\nmeta:\n  status: auto-snapshot\n---\n",
                     "---\nstatus: \"auto-snapshot'\n---\n"):
            self.assertFalse(mod.is_snapshot(text), text)

    # Background commands hold the reset (spec reset-background-command,
    # 2026-12-17): agent-term injects only when the roster says idle.

    def background(self, script="sleep 30; :"):
        """A child of the test runner shaped like a Bash-tool background
        command: a snapshot wrapper shell with the program under it."""
        snap = os.path.join(self.env["CLAUDE_HOME"], "shell-snapshots", "snapshot-zsh-t.sh")
        proc = subprocess.Popen(["/bin/sh", "-c", f": {snap}; {script}"])
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        for _ in range(50):
            ps = subprocess.run(["ps", "-axo", "pid=,ppid=,command="],
                                capture_output=True, text=True).stdout
            kids = [l.split(None, 2) for l in ps.splitlines()]
            kid = [k for k in kids if len(k) == 3 and k[1] == str(proc.pid)]
            if kid:
                return proc, int(kid[0][0])
            time.sleep(0.05)
        self.fail("setup: background child never appeared")

    def merged_with_handoff(self):
        self.merge()
        self.write_handoff(f"Current state: merged {self.sha()[:7]}, pushed\n")

    def test_background_command_blocks_once_and_is_named(self):
        _, kid = self.background()
        self.merged_with_handoff()
        rc, _, err = self.stop()
        self.assertEqual(rc, 2, err)
        self.assertIn(f"pid {kid}: sleep 30", err)
        self.assertIn("restart it detached", err)
        self.assertEqual(self.injected(), [])
        self.assertTrue(self.record()["bg_blocked"])

    def test_background_still_running_at_second_stop_asks_user(self):
        _, kid = self.background()
        self.merged_with_handoff()
        self.assertEqual(self.stop()[0], 2)
        rc, out, err = self.stop(active=True)
        self.assertEqual(rc, 0, err)
        msg = json.loads(out)["systemMessage"]
        self.assertIn(f"pid {kid}: sleep 30", msg)
        self.assertIn("`/clear` and then `/next-task`", msg)
        self.assertEqual(self.injected(), [])
        self.assertFalse(os.path.exists(self.record_path()))

    def test_background_stopped_after_block_queues_reset(self):
        proc, _ = self.background()
        self.merged_with_handoff()
        self.assertEqual(self.stop()[0], 2)
        proc.kill()
        proc.wait()
        rc, _, err = self.stop(active=True)
        self.assertEqual(rc, 0, err)
        self.assertEqual(self.injected(), ["inject --claude-session s1 /clear /next-task"])

    def test_plain_children_do_not_count(self):
        """MCP servers and hooks: children of Claude, never snapshot-wrapped."""
        proc = subprocess.Popen(["/bin/sh", "-c", "sleep 30; :"])
        self.addCleanup(proc.wait)
        self.addCleanup(proc.kill)
        self.merged_with_handoff()
        rc, _, err = self.stop()
        self.assertEqual(rc, 0, err)
        self.assertEqual(len(self.injected()), 1)

    def test_merge_message_warns_about_background_commands(self):
        rc, _, err = self.merge()
        self.assertEqual(rc, 2)
        self.assertIn("holds the reset", err)

    def test_conductor_and_garbage_payload_silent(self):
        rc, _, _ = run(AGENT_TERM_RESET, None, env={**self.env, "DEV_LEAD_CONDUCTOR": "1"},
                       raw="not json")
        self.assertEqual(rc, 0)
        rc, _, _ = run(AGENT_TERM_RESET, None, env=self.env, raw="not json")
        self.assertEqual(rc, 0)




class BackgroundCommands(unittest.TestCase):
    """The process-tree reading, on fixture tables shaped like a live session
    observed 2026-12-21 (claude 100 → MCP servers, snapshot wrappers)."""

    SNAP = "/bin/zsh -c source /Users/k/.claude/shell-snapshots/snapshot-zsh-x.sh && eval 'x'"

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="hamster-home-")
        self.addCleanup(shutil.rmtree, self.home, True)
        os.makedirs(os.path.join(self.home, "sessions"))

    def run_bg(self, table, start=900, roster=(100,)):
        from unittest import mock
        for pid in roster:
            open(os.path.join(self.home, "sessions", f"{pid}.json"), "w").close()
        with mock.patch.dict(os.environ, {"CLAUDE_HOME": self.home}):
            mod = load_hook(AGENT_TERM_RESET, "atr_bg")
            return mod.background_commands(table, start)

    def table(self, **extra):
        t = {1: (0, "launchd"), 50: (1, "agent-term"), 100: (50, "claude"),
             101: (100, "/Users/k/.local/bin/navigator-mcp"),
             102: (100, "npm exec @playwright/mcp@latest --isolated"),
             103: (102, "node playwright-mcp --isolated"),
             200: (100, self.SNAP), 201: (200, "npm run dev"),
             202: (201, "node vite"),
             899: (100, "/bin/sh -c python3 /p/hooks/agent-term-reset.py"),
             900: (899, "python3 /p/hooks/agent-term-reset.py")}
        t.update(extra)
        return t

    def test_names_program_under_wrapper_not_mcp_or_hook(self):
        self.assertEqual(self.run_bg(self.table()), [(201, "npm run dev")])

    def test_wrapper_without_program_named_as_shell(self):
        t = self.table()
        del t[201], t[202]
        self.assertEqual(self.run_bg(t), [(200, "(background shell)")])

    def test_hook_chain_never_counts_even_if_wrapped(self):
        t = self.table()
        t[899] = (100, self.SNAP)
        self.assertEqual(self.run_bg(t), [(201, "npm run dev")])

    def test_other_claude_sessions_ignored(self):
        t = self.table()
        t[300] = (50, "claude")
        t[301] = (300, self.SNAP)
        t[302] = (301, "sleep 99")
        self.assertEqual(self.run_bg(t, roster=(100, 300)), [(201, "npm run dev")])

    def test_program_name_fallback_without_roster(self):
        t = self.table()
        t[100] = (50, "/Users/k/.local/bin/claude --resume")
        self.assertEqual(self.run_bg(t, roster=()), [(201, "npm run dev")])

    def test_no_claude_ancestor_finds_nothing(self):
        t = self.table()
        t[100] = (50, "node something")
        self.assertEqual(self.run_bg(t, roster=()), [])
        self.assertEqual(self.run_bg({}, roster=()), [])

    def test_long_command_truncated(self):
        t = self.table()
        t[201] = (200, "x" * 300)
        (_, cmd), = self.run_bg(t)
        self.assertEqual(len(cmd), 120)
        self.assertTrue(cmd.endswith("..."))

    def test_ps_failure_fails_open(self):
        from unittest import mock
        mod = load_hook(AGENT_TERM_RESET, "atr_bg_ps")
        with mock.patch.object(mod.subprocess, "run", side_effect=OSError("no ps")):
            self.assertEqual(mod.process_table(), {})
            self.assertEqual(mod.background_commands(), [])


class NextCommand(unittest.TestCase):
    """What agent-term types after /clear: env, config, dev-lead, /standup."""

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="hamster-home-")
        self.state = tempfile.mkdtemp(prefix="hamster-state-")

    def next(self, env=None):
        from unittest import mock
        base = {k: v for k, v in os.environ.items()
                if not k.startswith("HAMSTER_") and k != "CLAUDE_PROJECT_DIR"}
        base.update({"CLAUDE_HOME": self.home, "HAMSTER_STATE": self.state}, **(env or {}))
        with mock.patch.dict(os.environ, base, clear=True):  # cwd: an empty dir, no project
            return load_hook(AGENT_TERM_RESET, "atr_next").next_command(tempfile.mkdtemp())

    def put(self, path, data):
        with open(path, "w") as fh:
            json.dump(data, fh)

    def test_default_is_standup(self):
        self.assertEqual(self.next(), "/standup")

    def test_dev_lead_enabled_means_next_task(self):
        self.put(os.path.join(self.home, "settings.json"),
                 {"enabledPlugins": {"dev-lead@local-plugins": True}})
        self.assertEqual(self.next(), "/next-task")

    def test_dev_lead_disabled_stays_standup(self):
        self.put(os.path.join(self.home, "settings.json"),
                 {"enabledPlugins": {"dev-lead@local-plugins": False,
                                     "dev-leadx@x": True}})
        self.assertEqual(self.next(), "/standup")

    def test_config_beats_dev_lead_and_env_beats_config(self):
        self.put(os.path.join(self.home, "settings.json"),
                 {"enabledPlugins": {"dev-lead@local-plugins": True}})
        self.put(os.path.join(self.state, "config.json"), {"reset_next": "/hamster:standup"})
        self.assertEqual(self.next(), "/hamster:standup")
        self.assertEqual(self.next({"HAMSTER_RESET_NEXT": "/loop"}), "/loop")

    def test_project_scope_enables_dev_lead_over_user_disable(self):
        """Kam's setup: dev-lead off at user scope, on in the project."""
        proj = tempfile.mkdtemp(prefix="hamster-proj-")
        os.makedirs(os.path.join(proj, ".claude"))
        self.put(os.path.join(self.home, "settings.json"),
                 {"enabledPlugins": {"dev-lead@local-plugins": False}})
        self.put(os.path.join(proj, ".claude", "settings.json"),
                 {"enabledPlugins": {"dev-lead@local-plugins": True}})
        self.assertEqual(self.next({"CLAUDE_PROJECT_DIR": proj}), "/next-task")
        self.put(os.path.join(proj, ".claude", "settings.local.json"),
                 {"enabledPlugins": {"dev-lead@local-plugins": False}})
        self.assertEqual(self.next({"CLAUDE_PROJECT_DIR": proj}), "/standup")

    def test_project_found_from_cwd_without_project_dir(self):
        repo = Repo(branch="main")
        sub = os.path.join(repo.dir, "src", "x")
        os.makedirs(sub)
        os.makedirs(os.path.join(repo.dir, ".claude"))
        self.put(os.path.join(repo.dir, ".claude", "settings.json"),
                 {"enabledPlugins": {"dev-lead@local-plugins": True}})
        from unittest import mock
        base = {k: v for k, v in os.environ.items()
                if not k.startswith("HAMSTER_") and k != "CLAUDE_PROJECT_DIR"}
        base.update({"CLAUDE_HOME": self.home, "HAMSTER_STATE": self.state})
        with mock.patch.dict(os.environ, base, clear=True):
            self.assertEqual(load_hook(AGENT_TERM_RESET, "atr_cwd").next_command(sub), "/next-task")

    def test_armed_merge_message_names_project_next_command(self):
        repo = Repo(branch="main")
        os.makedirs(os.path.join(repo.dir, ".claude", "handoffs"))
        self.put(os.path.join(repo.dir, ".claude", "settings.json"),
                 {"enabledPlugins": {"dev-lead@local-plugins": True}})
        bin_dir = tempfile.mkdtemp(prefix="hamster-fake-at-")
        fake = os.path.join(bin_dir, "agent-term")
        with open(fake, "w") as fh:
            fh.write(FAKE_AGENT_TERM)
        os.chmod(fake, 0o755)
        log = os.path.join(bin_dir, "calls.log")
        repo.git("checkout", "-q", "-b", "f")
        add_file(repo, "f.txt")
        repo.git("checkout", "-q", "main")
        repo.git("merge", "-q", "--no-ff", "-m", "m", "f")
        rc, _, err = run(AGENT_TERM_RESET, {"hook_event_name": "PostToolUse", "session_id": "s",
                                            "cwd": repo.dir, "tool_input": {"command": "git merge f"}},
                         env={"AGENT_TERM_SESSION": "x", "FAKE_AT_LOG": log,
                              "PATH": bin_dir + os.pathsep + os.environ["PATH"],
                              "HAMSTER_HANDOFF_DUE_DIR": tempfile.mkdtemp()})
        self.assertEqual(rc, 2, err)
        self.assertIn("then `/next-task`", err)
        with open(log) as fh:
            self.assertIn("/clear /next-task", fh.read())

    def test_garbage_values_ignored(self):
        self.put(os.path.join(self.state, "config.json"), {"reset_next": "rm -rf"})
        with open(os.path.join(self.home, "settings.json"), "w") as fh:
            fh.write("{bad")
        self.assertEqual(self.next({"HAMSTER_RESET_NEXT": "nope"}), "/standup")

    def test_hamster_reset_zero_disables(self):
        repo = Repo(branch="main")
        os.makedirs(os.path.join(repo.dir, ".claude", "handoffs"))
        repo.git("checkout", "-q", "-b", "f")
        add_file(repo, "f.txt")
        repo.git("checkout", "-q", "main")
        repo.git("merge", "-q", "--no-ff", "-m", "m", "f")
        rc, _, err = run(AGENT_TERM_RESET, {"hook_event_name": "PostToolUse", "session_id": "s",
                                            "cwd": repo.dir, "tool_input": {"command": "git merge f"}},
                         env={"AGENT_TERM_SESSION": "x", "HAMSTER_RESET": "0"})
        self.assertEqual((rc, err), (0, ""))


if __name__ == "__main__":
    unittest.main()
