#!/usr/bin/env python3
"""SkillOpt Sleep: clean-room skill optimizer for Antigravity workspaces.

Uses the shared stdlib-only `core.py` module with an injectable REST model
caller (Gemini via `x-goog-api-key`, Anthropic, or OpenAI / `OPENAI_BASE_URL`),
quota-aware ranked-list model locking (no mid-eval fallback, no self-judging),
and isolated `git worktree` delivery with live SHA-256 verification.
"""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
import datetime
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
from typing import Any
import urllib.error
import urllib.request

# Allow running both as `python3 sidecar/runner.py` and as an imported module.
_THIS_DIR = Path(__file__).resolve().parent
if str(_THIS_DIR) not in sys.path:
  sys.path.insert(0, str(_THIS_DIR))

import core  # pylint: disable=g-import-not-at-top

DEFAULT_GEMINI_TARGETS = (
    "gemini-flash-latest",
    "gemini-3.8-flash",
    "gemini-3.5-flash-lite",
)
DEFAULT_GEMINI_JUDGES = (
    "gemini-pro-latest",
    "gemini-3.8-flash",
    "gemini-flash-latest",
)
DEFAULT_GEMINI_OPTIMIZERS = (
    "gemini-pro-latest",
    "gemini-flash-latest",
    "gemini-3.8-flash",
)

_ENV_ASSIGN_RE = re.compile(
    r"^(?:export\s+)?([A-Z0-9_]+)\s*=\s*([\"']?)(.*?)\2\s*(?:#.*)?$"
)
_SKILL_REF_RE = re.compile(r"(?:skills/|_agents/skills/)([\w-]+)/SKILL\.md")
_CORRECTION_RE = re.compile(
    r"\b(?:not what i meant|don't do that|that's wrong|fix this|undo|redo|"
    r"revert|incorrect|too complex|obtuse|broken)\b",
    re.IGNORECASE,
)
_METADATA_RE = re.compile(
    r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", re.DOTALL
)
_SYSTEM_MSG_RE = re.compile(r"<SYSTEM_MESSAGE>.*?</SYSTEM_MESSAGE>", re.DOTALL)
_USER_REQ_RE = re.compile(r"</?USER_REQUEST>")


def read_env_or_profile(
    var_name: str,
    profile_paths: Sequence[Path] | None = None,
) -> str:
  """Reads an env var, falling back to uncommented shell-profile assignments."""
  value = os.environ.get(var_name, "").strip()
  if value:
    return value
  paths = profile_paths if profile_paths is not None else (
      Path.home() / ".bashrc",
      Path.home() / ".profile",
      Path.home() / ".zshrc",
  )
  for path in paths:
    if not path.is_file():
      continue
    try:
      for raw_line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
          continue
        match = _ENV_ASSIGN_RE.match(line)
        if match and match.group(1) == var_name and match.group(3):
          return match.group(3).strip()
    except OSError:
      continue
  return ""


def _post_json(
    url: str,
    payload: Mapping[str, Any],
    headers: Mapping[str, str],
    *,
    timeout: int = 90,
    max_retries: int = 2,
    secrets: Sequence[str] = (),
) -> dict[str, Any]:
  """POSTs JSON with bounded retry on transient errors and redacted failures."""
  body = json.dumps(payload).encode("utf-8")
  last_msg = "unknown error"
  last_retryable = False
  last_quota = False
  for attempt in range(1, max_retries + 1):
    req = urllib.request.Request(
        url, data=body, headers=dict(headers), method="POST"
    )
    try:
      with urllib.request.urlopen(req, timeout=timeout) as resp:
        parsed = json.loads(resp.read().decode("utf-8"))
        if not isinstance(parsed, dict):
          raise core.ModelCallError("Provider returned non-object JSON.")
        return parsed
    except urllib.error.HTTPError as e:
      last_quota = e.code == 429
      last_retryable = e.code in (500, 502, 503, 504)
      last_msg = core.redact_secrets(
          f"HTTP {e.code}: {e.reason}", extra_secrets=secrets
      )
      if not last_retryable or attempt == max_retries:
        break
      time.sleep(2**attempt)
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
      last_retryable = True
      last_msg = core.redact_secrets(str(e), extra_secrets=secrets)[:240]
      if attempt == max_retries:
        break
      time.sleep(2**attempt)
  raise core.ModelCallError(
      last_msg, retryable=last_retryable, quota_exhausted=last_quota
  )


def make_rest_caller(provider: str = "gemini") -> core.ModelCaller:
  """Builds a single-provider, no-fallback REST `core.ModelCaller`."""
  if provider == "gemini":
    api_key = read_env_or_profile("GEMINI_API_KEY")
    if not api_key:
      raise core.ModelCallError("GEMINI_API_KEY is not set.")

    def _call_gemini(
        *,
        model: str,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.2,
        json_mode: bool = False,
        response_schema: Mapping[str, Any] | None = None,
    ) -> str:
      url = (
          "https://generativelanguage.googleapis.com/v1beta/models/"
          f"{model}:generateContent"
      )
      gen_cfg: dict[str, Any] = {"temperature": temperature}
      if json_mode:
        gen_cfg["responseMimeType"] = "application/json"
      if response_schema is not None:
        gen_cfg["responseSchema"] = dict(response_schema)
      payload: dict[str, Any] = {
          "contents": [{"parts": [{"text": prompt}]}],
          "generationConfig": gen_cfg,
      }
      if system_instruction:
        payload["system_instruction"] = {
            "parts": [{"text": system_instruction}]
        }
      data = _post_json(
          url,
          payload,
          {
              "Content-Type": "application/json",
              "x-goog-api-key": api_key,
          },
          secrets=(api_key,),
      )
      cands = data.get("candidates") or []
      if not cands:
        raise core.ModelCallError(f"Gemini {model} returned no candidates.")
      parts = cands[0].get("content", {}).get("parts") or []
      text = "".join(str(p.get("text", "")) for p in parts).strip()
      if not text:
        raise core.ModelCallError(f"Gemini {model} returned an empty reply.")
      return text

    return _call_gemini

  if provider == "anthropic":
    api_key = read_env_or_profile("ANTHROPIC_API_KEY")
    if not api_key:
      raise core.ModelCallError("ANTHROPIC_API_KEY is not set.")

    def _call_anthropic(
        *,
        model: str,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.2,
        json_mode: bool = False,
        response_schema: Mapping[str, Any] | None = None,
    ) -> str:
      del json_mode, response_schema
      payload: dict[str, Any] = {
          "model": model,
          "max_tokens": 4096,
          "temperature": temperature,
          "messages": [{"role": "user", "content": prompt}],
      }
      if system_instruction:
        payload["system"] = system_instruction
      data = _post_json(
          "https://api.anthropic.com/v1/messages",
          payload,
          {
              "x-api-key": api_key,
              "anthropic-version": "2023-06-01",
              "content-type": "application/json",
          },
          secrets=(api_key,),
      )
      blocks = data.get("content") or []
      text = "".join(str(b.get("text", "")) for b in blocks).strip()
      if not text:
        raise core.ModelCallError(f"Anthropic {model} returned an empty reply.")
      return text

    return _call_anthropic

  if provider == "openai":
    api_key = read_env_or_profile("OPENAI_API_KEY")
    if not api_key:
      raise core.ModelCallError("OPENAI_API_KEY is not set.")
    base_url = (
        read_env_or_profile("OPENAI_BASE_URL") or "https://api.openai.com/v1"
    ).rstrip("/")

    def _call_openai(
        *,
        model: str,
        prompt: str,
        system_instruction: str | None = None,
        temperature: float = 0.2,
        json_mode: bool = False,
        response_schema: Mapping[str, Any] | None = None,
    ) -> str:
      del response_schema
      messages: list[dict[str, str]] = []
      if system_instruction:
        messages.append({"role": "system", "content": system_instruction})
      messages.append({"role": "user", "content": prompt})
      payload: dict[str, Any] = {
          "model": model,
          "temperature": temperature,
          "messages": messages,
      }
      if json_mode:
        payload["response_format"] = {"type": "json_object"}
      data = _post_json(
          f"{base_url}/chat/completions",
          payload,
          {
              "Authorization": f"Bearer {api_key}",
              "Content-Type": "application/json",
          },
          secrets=(api_key,),
      )
      choices = data.get("choices") or []
      text = (
          str(choices[0].get("message", {}).get("content") or "").strip()
          if choices
          else ""
      )
      if not text:
        raise core.ModelCallError(f"OpenAI {model} returned an empty reply.")
      return text

    return _call_openai

  raise ValueError(f"Unsupported provider: {provider!r}")


def clean_error_content(raw_content: str) -> str:
  """Extracts a concise, secret-redacted error message."""
  cleaned = _SYSTEM_MSG_RE.sub("", raw_content)
  if "Encountered error in tool execution:" in cleaned:
    cleaned = cleaned.split("Encountered error in tool execution:", 1)[1]
  elif "Traceback (most recent call last):" in cleaned:
    tail = cleaned.split("Traceback (most recent call last):", 1)[1]
    lines = [ln.strip() for ln in tail.splitlines() if ln.strip()]
    cleaned = "\n".join(lines[-3:]) if lines else cleaned
  return core.redact_secrets(cleaned.strip())[:300]


def clean_user_correction(raw_prompt: str) -> str:
  """Strips system/metadata wrappers and redacts secrets from a user prompt."""
  cleaned = _SYSTEM_MSG_RE.sub("", raw_prompt)
  cleaned = _METADATA_RE.sub("", cleaned)
  cleaned = _USER_REQ_RE.sub("", cleaned)
  cleaned = re.sub(r"\s+", " ", cleaned).strip()
  return core.redact_secrets(cleaned)[:300]


def _extract_loaded_skills(step: Mapping[str, Any]) -> set[str]:
  """Extracts skill names from explicit file-read tool calls in a step."""
  found: set[str] = set()
  for call in step.get("tool_calls") or []:
    if not isinstance(call, dict):
      continue
    args = call.get("args") or {}
    if isinstance(args, dict):
      for value in args.values():
        if isinstance(value, str):
          for match in _SKILL_REF_RE.finditer(value):
            found.add(match.group(1))
  return found


def harvest_friction(
    lookback_hours: int = 48,
    search_dirs: Sequence[Path] | None = None,
) -> dict[str, dict[str, list[str]]]:
  """Scans Antigravity compact transcripts without double-counting."""
  dirs = search_dirs if search_dirs is not None else (
      Path.home() / ".gemini" / "antigravity" / "brain",
  )
  cutoff = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(
      hours=lookback_hours
  )
  friction_map: dict[str, dict[str, list[str]]] = {}
  seen_files: set[Path] = set()

  for base_dir in dirs:
    if not base_dir.exists():
      continue
    for log_path in base_dir.glob("*/.system_generated/logs/transcript.jsonl"):
      resolved = log_path.resolve()
      if resolved in seen_files or log_path.name == "transcript_full.jsonl":
        continue
      seen_files.add(resolved)
      try:
        mtime = datetime.datetime.fromtimestamp(
            log_path.stat().st_mtime, tz=datetime.timezone.utc
        )
        if mtime < cutoff:
          continue
        active_skills: set[str] = set()
        with log_path.open("r", encoding="utf-8", errors="ignore") as f:
          for raw_line in f:
            raw_line = raw_line.strip()
            if not raw_line:
              continue
            try:
              step = json.loads(raw_line)
            except json.JSONDecodeError:
              continue
            if not isinstance(step, dict):
              continue
            step_type = step.get("type", "")
            if step_type == "SYSTEM_MESSAGE":
              continue
            if step_type == "PLANNER_RESPONSE":
              loaded = _extract_loaded_skills(step)
              if loaded:
                active_skills = loaded
              continue
            content = step.get("content", "")
            if not isinstance(content, str):
              continue
            if step_type == "ERROR_MESSAGE" or (
                step.get("status") == "ERROR"
                or "Encountered error in tool execution" in content
            ):
              cleaned = clean_error_content(content)
              if cleaned and len(active_skills) == 1:
                skill = next(iter(active_skills))
                friction_map.setdefault(
                    skill, {"errors": [], "corrections": []}
                )["errors"].append(cleaned)
            elif step_type == "USER_INPUT":
              source = step.get("source")
              if source is not None and source != "USER_EXPLICIT":
                continue
              if content.lstrip().startswith("<SYSTEM_MESSAGE>"):
                continue
              cleaned_corr = clean_user_correction(content)
              if (
                  cleaned_corr
                  and len(active_skills) == 1
                  and _CORRECTION_RE.search(cleaned_corr)
              ):
                skill = next(iter(active_skills))
                friction_map.setdefault(
                    skill, {"errors": [], "corrections": []}
                )["corrections"].append(cleaned_corr)
      except (OSError, ValueError):
        continue
  return friction_map


def discover_skill_paths(search_roots: Sequence[Path]) -> list[Path]:
  """Discovers SKILL.md files across roots, deduplicating resolved symlinks."""
  seen: set[Path] = set()
  discovered: list[Path] = []
  for root in search_roots:
    if not root.exists():
      continue
    for path in sorted(root.glob("**/SKILL.md")):
      resolved = path.resolve()
      if resolved not in seen:
        seen.add(resolved)
        discovered.append(resolved)
  return discovered


def build_tasks(
    skill_name: str,
    friction: Mapping[str, Sequence[str]],
    skill_content: str,
) -> list[dict[str, Any]]:
  """Builds a stratified mixed hash-split task list from friction + rules."""
  raw: list[dict[str, Any]] = []
  for i, corr in enumerate(list(friction.get("corrections", ()))[:4], start=1):
    raw.append({
        "id": f"{skill_name}_corr_{i}",
        "category": "correction",
        "query": f"How should the agent handle: {corr[:100]}?",
        "description": f"Avoid the corrected failure mode: {corr[:160]}",
    })
  for i, err in enumerate(list(friction.get("errors", ()))[:4], start=1):
    raw.append({
        "id": f"{skill_name}_err_{i}",
        "category": "error",
        "query": f"What precaution prevents this failure: {err[:100]}?",
        "description": f"Prevent tool error matching: {err[:160]}",
    })
  tasks = core.assign_mixed_hash_split(
      raw, category_key="category", split_key="type"
  )
  bullets = [
      ln.strip().lstrip("-* \t")
      for ln in skill_content.splitlines()
      if ln.strip().startswith(("-", "*")) and len(ln.strip()) > 20
  ]
  rule_counts = {"train": 1, "val": 1}
  while bullets:
    n_train = sum(1 for t in tasks if t["type"] == "train")
    n_val = sum(1 for t in tasks if t["type"] == "val")
    if n_train >= 2 and n_val >= 2:
      break
    split = "train" if (n_train <= n_val and n_train < 2) else "val"
    rule = bullets.pop(0)
    idx = rule_counts[split]
    rule_counts[split] += 1
    tasks.append({
        "id": f"{skill_name}_{split}_rule_{idx}",
        "type": split,
        "query": f"In this skill, what rule governs: {rule[:80]}?",
        "description": f"Follow the skill rule: {rule[:140]}",
    })
  return tasks


def deliver_update(
    skill_name: str,
    skill_path: Path,
    baseline_sha256: str,
    best_content: str,
    summary: str,
) -> Path:
  """Commits an update in an isolated git worktree (or ~/.skillopt/staging)."""
  live_sha = core.sha256_text(skill_path.read_text(encoding="utf-8"))
  if live_sha != baseline_sha256:
    raise RuntimeError(
        f"Refusing to deliver {skill_path}: live SHA-256 changed since baseline."
    )

  commit_msg = (
      f"Clarifies {skill_name} instructions via SkillOpt Sleep.\n\n{summary}\n"
  )
  probe = subprocess.run(
      ["git", "rev-parse", "--show-toplevel"],
      cwd=skill_path.parent,
      capture_output=True,
      text=True,
      check=False,
  )
  if probe.returncode == 0 and probe.stdout.strip():
    repo_root = Path(probe.stdout.strip()).resolve()
    rel_path = skill_path.resolve().relative_to(repo_root)
    status = subprocess.run(
        ["git", "status", "--porcelain", "--", str(rel_path)],
        cwd=repo_root,
        capture_output=True,
        text=True,
        check=False,
    )
    if status.returncode == 0 and not status.stdout.strip():
      stamp = datetime.datetime.now(datetime.timezone.utc).strftime(
          "%Y%m%d-%H%M%S"
      )
      branch = f"skillopt/{skill_name}-{stamp}"
      suffix = 2
      while (
          subprocess.run(
              ["git", "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"],
              cwd=repo_root,
              check=False,
          ).returncode
          == 0
      ):
        branch = f"skillopt/{skill_name}-{stamp}-{suffix}"
        suffix += 1
      committed = False
      with tempfile.TemporaryDirectory(prefix="skillopt_wt_") as tmp:
        wt_dir = Path(tmp) / "wt"
        subprocess.run(
            ["git", "worktree", "add", "-b", branch, str(wt_dir), "HEAD"],
            cwd=repo_root,
            check=True,
            capture_output=True,
            text=True,
        )
        try:
          wt_target = wt_dir / rel_path
          wt_target.write_text(best_content, encoding="utf-8")
          subprocess.run(
              ["git", "add", str(rel_path)], cwd=wt_dir, check=True
          )
          subprocess.run(
              ["git", "commit", "-m", commit_msg],
              cwd=wt_dir,
              check=True,
              capture_output=True,
              text=True,
          )
          committed = True
        finally:
          subprocess.run(
              ["git", "worktree", "remove", "--force", str(wt_dir)],
              cwd=repo_root,
              check=False,
              capture_output=True,
          )
          if not committed:
            subprocess.run(
                ["git", "branch", "-D", branch],
                cwd=repo_root,
                check=False,
                capture_output=True,
            )
      print(
          f"Committed update on local branch '{branch}' (working tree"
          " untouched)."
      )
      return repo_root
    print(
        f"Note: {rel_path} has uncommitted or untracked changes; staging under"
        " ~/.skillopt/staging/ instead of creating a git branch."
    )

  staging_dir = Path.home() / ".skillopt" / "staging" / skill_name
  staging_dir.mkdir(parents=True, exist_ok=True)
  out_file = staging_dir / "SKILL.md"
  out_file.write_text(best_content, encoding="utf-8")
  (staging_dir / "README.md").write_text(commit_msg, encoding="utf-8")
  print(f"Staged optimized skill at {out_file}")
  return out_file


def _parse_csv(raw: str | None, default: tuple[str, ...]) -> tuple[str, ...]:
  if not raw:
    return default
  items = tuple(part.strip() for part in raw.split(",") if part.strip())
  return items or default


def main() -> None:
  parser = argparse.ArgumentParser(
      description="SkillOpt Sleep optimizer for Antigravity skills."
  )
  parser.add_argument("--provider", choices=("gemini", "anthropic", "openai"), default="gemini")
  parser.add_argument("--top_k", type=int, default=3)
  parser.add_argument("--lookback_hours", type=int, default=48)
  parser.add_argument("--mode", choices=("run", "dry-run", "harvest"), default="run")
  parser.add_argument("--preferences", default=None)
  parser.add_argument("--target_models", default=None)
  parser.add_argument("--judge_models", default=None)
  parser.add_argument("--optimizer_models", default=None)
  parser.add_argument(
      "--brain_dir",
      default=None,
      help="Optional transcript brain directory override.",
  )
  args = parser.parse_args()

  if args.provider != "gemini" and args.mode != "harvest":
    if not (args.target_models and args.judge_models and args.optimizer_models):
      parser.error(
          f"--provider {args.provider} requires explicit --target_models,"
          " --judge_models, and --optimizer_models."
      )

  search_dirs = (Path(args.brain_dir).expanduser(),) if args.brain_dir else None
  friction_map = harvest_friction(args.lookback_hours, search_dirs=search_dirs)
  candidate_paths = discover_skill_paths((
      Path.cwd() / ".agents" / "skills",
      Path.home() / ".agents" / "skills",
      Path.home() / ".gemini" / "config" / "skills",
      Path.home() / "Documents" / "skills",
  ))
  ranked = []
  for path in candidate_paths:
    name = path.parent.name
    fdata = friction_map.get(name, {"errors": [], "corrections": []})
    volume = len(fdata["errors"]) + len(fdata["corrections"])
    if volume > 0:
      ranked.append((volume, name, path, fdata))
  ranked.sort(key=lambda item: item[0], reverse=True)
  selected = ranked[: args.top_k]
  if not selected:
    print("No active transcript friction found across discovered skills.")
    return

  if args.mode == "harvest":
    for volume, name, _, fdata in selected:
      print(
          f"- {name}: {volume} total ({len(fdata['corrections'])} corrections,"
          f" {len(fdata['errors'])} errors)"
      )
    return

  caller = make_rest_caller(args.provider)
  models = core.select_and_lock_models(
      caller,
      target_candidates=_parse_csv(args.target_models, DEFAULT_GEMINI_TARGETS),
      judge_candidates=_parse_csv(args.judge_models, DEFAULT_GEMINI_JUDGES),
      optimizer_candidates=_parse_csv(
          args.optimizer_models, DEFAULT_GEMINI_OPTIMIZERS
      ),
  )
  print(
      f"Locked models: target={models.target}, judge={models.judge},"
      f" optimizer={models.optimizer}"
  )

  for _, name, path, fdata in selected:
    baseline = path.read_text(encoding="utf-8")
    base_sha = core.sha256_text(baseline)
    tasks = build_tasks(name, fdata, baseline)
    try:
      if args.mode == "dry-run":
        base_sum = core.evaluate_skill(
            caller,
            skill_text=baseline,
            tasks=tasks,
            target_model=models.target,
            judge_model=models.judge,
        )
        print(
            f"[{name}] DRY_RUN Train={base_sum.train_score:.1%},"
            f" Val={base_sum.val_score:.1%}"
        )
        continue
      res = core.run_optimization_loop(
          caller,
          baseline_content=baseline,
          tasks=tasks,
          models=models,
          preferences=args.preferences,
      )
    except core.EvaluationError as e:
      print(f"[{name}] EVAL_ERROR: {e}", file=sys.stderr)
      continue
    print(
        f"[{name}] {res.status}: Train {res.base_train:.1%} ->"
        f" {res.best_train:.1%}, Val {res.base_val:.1%} -> {res.best_val:.1%}"
    )
    if res.status == "IMPROVED":
      summary = (
          f"Val: {res.base_val:.1%} -> {res.best_val:.1%}; "
          f"Train: {res.base_train:.1%} -> {res.best_train:.1%}; "
          f"Diff: {res.diff_ratio:.1%}."
      )
      deliver_update(name, path, base_sha, res.best_content, summary)


if __name__ == "__main__":
  main()
