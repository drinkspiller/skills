"""Offline unit tests for the public SkillOpt Sleep sidecar helper."""

import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import urllib.request

_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
  sys.path.insert(0, str(_THIS_DIR))

import core  # pylint: disable=g-import-not-at-top
import runner  # pylint: disable=g-import-not-at-top


class _FakeResponse(io.BytesIO):

  def __enter__(self):
    return self

  def __exit__(self, *args):
    self.close()


class RunnerTest(unittest.TestCase):

  def test_read_env_or_profile_ignores_commented_lines(self):
    with tempfile.TemporaryDirectory() as tmp:
      rc = Path(tmp) / ".bashrc"
      rc.write_text(
          "# export GEMINI_API_KEY=commented_out\n"
          "   # GEMINI_API_KEY=also_commented\n"
          'export GEMINI_API_KEY="real_key_123"\n',
          encoding="utf-8",
      )
      with mock.patch.dict(os.environ, {}, clear=True):
        self.assertEqual(
            runner.read_env_or_profile("GEMINI_API_KEY", (rc,)),
            "real_key_123",
        )

  def test_gemini_caller_uses_header_not_query_param(self):
    captured = {}

    def fake_urlopen(req, timeout=0):
      del timeout
      captured["url"] = req.full_url
      captured["headers"] = {k.lower(): v for k, v in req.header_items()}
      body = json.dumps(
          {"candidates": [{"content": {"parts": [{"text": "hello"}]}}]}
      ).encode("utf-8")
      return _FakeResponse(body)

    with mock.patch.dict(os.environ, {"GEMINI_API_KEY": "secret_xyz"}, clear=True):
      with mock.patch.object(urllib.request, "urlopen", side_effect=fake_urlopen):
        caller = runner.make_rest_caller("gemini")
        out = caller(model="gemini-flash-latest", prompt="hi")
    self.assertEqual(out, "hello")
    self.assertNotIn("secret_xyz", captured["url"])
    self.assertNotIn("?key=", captured["url"])
    self.assertEqual(captured["headers"]["x-goog-api-key"], "secret_xyz")

  def test_openai_caller_honors_openai_base_url(self):
    captured = {}

    def fake_urlopen(req, timeout=0):
      del timeout
      captured["url"] = req.full_url
      body = json.dumps(
          {"choices": [{"message": {"content": "ok"}}]}
      ).encode("utf-8")
      return _FakeResponse(body)

    env = {
        "OPENAI_API_KEY": "sk-testsecret1234567890",
        "OPENAI_BASE_URL": "http://localhost:8082/v1/",
    }
    with mock.patch.dict(os.environ, env, clear=True):
      with mock.patch.object(urllib.request, "urlopen", side_effect=fake_urlopen):
        caller = runner.make_rest_caller("openai")
        self.assertEqual(caller(model="local-model", prompt="hi"), "ok")
    self.assertEqual(captured["url"], "http://localhost:8082/v1/chat/completions")

  def test_harvest_friction_skips_transcript_full_and_system_messages(self):
    with tempfile.TemporaryDirectory() as tmp:
      logs = Path(tmp) / "conv1" / ".system_generated" / "logs"
      logs.mkdir(parents=True)
      lines = [
          {"type": "SYSTEM_MESSAGE", "content": "Encountered error in tool execution: ignore"},
          {
              "type": "PLANNER_RESPONSE",
              "tool_calls": [
                  {"name": "read_file", "args": {"Path": "/x/skills/demo/SKILL.md"}}
              ],
          },
          {
              "type": "GENERIC",
              "status": "ERROR",
              "content": "Encountered error in tool execution: boom",
          },
          {
              "type": "USER_INPUT",
              "content": "<USER_REQUEST>that's wrong, fix this</USER_REQUEST>",
          },
      ]
      payload = "\n".join(json.dumps(x) for x in lines) + "\n"
      (logs / "transcript.jsonl").write_text(payload, encoding="utf-8")
      (logs / "transcript_full.jsonl").write_text(payload, encoding="utf-8")

      friction = runner.harvest_friction(lookback_hours=24, search_dirs=(Path(tmp),))
      self.assertEqual(len(friction["demo"]["errors"]), 1)
      self.assertEqual(len(friction["demo"]["corrections"]), 1)

  def test_discover_skill_paths_deduplicates_symlinks(self):
    with tempfile.TemporaryDirectory() as tmp:
      real = Path(tmp) / "real" / "demo"
      real.mkdir(parents=True)
      (real / "SKILL.md").write_text("---\nname: demo\n---\n", encoding="utf-8")
      link = Path(tmp) / "link"
      link.symlink_to(Path(tmp) / "real")
      found = runner.discover_skill_paths((Path(tmp) / "real", link))
      self.assertEqual(len(found), 1)

  def test_deliver_update_uses_worktree_and_leaves_working_tree_untouched(self):
    with tempfile.TemporaryDirectory() as tmp:
      repo = Path(tmp)
      subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
      subprocess.run(["git", "config", "user.name", "tester"], cwd=repo, check=True)
      subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
      skill = repo / "demo" / "SKILL.md"
      skill.parent.mkdir()
      skill.write_text("v1\n", encoding="utf-8")
      wip = repo / "wip.txt"
      wip.write_text("base\n", encoding="utf-8")
      subprocess.run(["git", "add", "."], cwd=repo, check=True)
      subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)
      wip.write_text("dirty wip\n", encoding="utf-8")

      runner.deliver_update("demo", skill, core.sha256_text("v1\n"), "v2\n", "ok")

      branch = subprocess.check_output(
          ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=repo, text=True
      ).strip()
      self.assertEqual(branch, "main")
      self.assertEqual(skill.read_text(encoding="utf-8"), "v1\n")
      self.assertEqual(wip.read_text(encoding="utf-8"), "dirty wip\n")
      branches = subprocess.check_output(["git", "branch"], cwd=repo, text=True)
      self.assertIn("skillopt/demo-", branches)


  def test_deliver_update_handles_repeat_runs_and_dirty_skill_fallback(self):
    with tempfile.TemporaryDirectory() as tmp:
      repo = Path(tmp) / "repo"
      repo.mkdir()
      subprocess.run(["git", "init", "-b", "main"], cwd=repo, check=True, capture_output=True)
      subprocess.run(["git", "config", "user.name", "tester"], cwd=repo, check=True)
      subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
      skill = repo / "demo" / "SKILL.md"
      skill.parent.mkdir()
      skill.write_text("v1\n", encoding="utf-8")
      subprocess.run(["git", "add", "."], cwd=repo, check=True)
      subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True, capture_output=True)

      runner.deliver_update("demo", skill, core.sha256_text("v1\n"), "v2\n", "ok1")
      runner.deliver_update("demo", skill, core.sha256_text("v1\n"), "v3\n", "ok2")
      branches = [
          b.strip()
          for b in subprocess.check_output(["git", "branch"], cwd=repo, text=True).splitlines()
          if "skillopt/demo-" in b
      ]
      self.assertEqual(len(branches), 2)

      skill.write_text("dirty\n", encoding="utf-8")
      fake_home = Path(tmp) / "home"
      with mock.patch.object(Path, "home", return_value=fake_home):
        out = runner.deliver_update(
            "demo", skill, core.sha256_text("dirty\n"), "v4\n", "ok3"
        )
      self.assertEqual(out, fake_home / ".skillopt" / "staging" / "demo" / "SKILL.md")

  def test_harvest_friction_survives_bad_line_and_skips_non_explicit_user(self):
    with tempfile.TemporaryDirectory() as tmp:
      logs = Path(tmp) / "conv1" / ".system_generated" / "logs"
      logs.mkdir(parents=True)
      payload = "\n".join([
          "{truncated json",
          json.dumps({
              "type": "PLANNER_RESPONSE",
              "tool_calls": [{"name": "read_file", "args": {"Path": "/x/skills/demo/SKILL.md"}}],
          }),
          json.dumps({"type": "USER_INPUT", "source": "SYSTEM", "content": "this is broken"}),
          json.dumps({"type": "USER_INPUT", "source": "USER_EXPLICIT", "content": "that's wrong"}),
      ]) + "\n"
      (logs / "transcript.jsonl").write_text(payload, encoding="utf-8")
      friction = runner.harvest_friction(lookback_hours=24, search_dirs=(Path(tmp),))
      self.assertEqual(friction["demo"]["corrections"], ["that's wrong"])


if __name__ == "__main__":
  unittest.main()
