"""Record an AI coding session so the hosted demo can replay it.

    projectviewer record <repo> -o session.jsonl --title "A bug fix"

Why: the hosted demo has no server, so it cannot show live AI activity. A recording lets it replay a
real session instead: each prompt you gave Claude, then each file Claude edited, with the map and the
changes updating step by step, exactly as `serve` showed them.

What is saved (one JSON object per line):
- a "start" line: the project name, the commit the session started from, and the content of any
  Python file that already differed from that commit (so the replay starts where you started);
- a "step" line per Claude Code hook event: the event, tool, file and prompt (if the hook sends
  prompts), plus the full content of every Python file of the project that changed since the last
  step. Edits made by shell commands are caught too, because files are compared, not tool inputs.

Privacy: only Python files the analyser maps are saved (never .env or other files), paths are
relative to the project, and no local path or session id is written. Prompts are what you typed:
read the file before you publish it.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import threading
import time
from pathlib import Path

from projectviewer.analyzers.python.mapper import discover

KEEP = ("event", "tool", "file", "prompt")


def _git(root: Path, *args: str) -> str | None:
    r = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def _read(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def _digest(text: str | None) -> str | None:
    return None if text is None else hashlib.sha1(text.encode()).hexdigest()


class Recorder:
    """Appends a session to a JSON Lines file. `step(event)` is called for every accepted hook event."""

    def __init__(self, root: Path, out: Path, title: str = ""):
        self.root = Path(root).resolve()
        self.out = Path(out)
        self._lock = threading.Lock()
        base = (_git(self.root, "rev-parse", "HEAD") or "").strip()
        if not base:
            raise ValueError(f"not a git repository with commits: {self.root}")
        self._seen: dict[str, str | None] = {}
        start: dict[str, str | None] = {}
        for rel in discover(self.root):
            text = _read(self.root / rel)
            self._seen[rel] = _digest(text)
            if text is not None and text != _git(self.root, "show", f"{base}:{rel}"):
                start[rel] = text  # uncommitted at the start (or untracked): the replay needs it
        self._write(
            {
                "kind": "start",
                "title": title or f"Coding {self.root.name} with Claude",
                "project": self.root.name,
                "base": base,
                "at": _now(),
                "files": start,
            }
        )

    def _changed(self) -> dict[str, str | None]:
        """Python files whose content changed since the last step (None = deleted)."""
        now = {}
        for rel in discover(self.root):
            text = _read(self.root / rel)
            if _digest(text) != self._seen.get(rel):
                now[rel] = text
        for rel in set(self._seen) - set(discover(self.root)):
            if self._seen[rel] is not None:
                now[rel] = None
        for rel, text in now.items():
            self._seen[rel] = _digest(text)
        return now

    def step(self, event: dict) -> None:
        with self._lock:
            line = {"kind": "step", "at": event.get("at") or _now()}
            line.update({k: event[k] for k in KEEP if event.get(k)})
            line["files"] = self._changed()
            self._write(line)

    def _write(self, obj: dict) -> None:
        with self.out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(obj, ensure_ascii=False) + "\n")


def _now() -> int:
    return int(time.time() * 1000)


def load(path: Path) -> tuple[dict, list[dict]]:
    """(start, steps) of a recorded session."""
    lines = [json.loads(s) for s in Path(path).read_text(encoding="utf-8").splitlines() if s.strip()]
    if not lines or lines[0].get("kind") != "start":
        raise ValueError(f"not a projectViewer session recording: {path}")
    return lines[0], [s for s in lines[1:] if s.get("kind") == "step"]


def review(path: Path) -> str:
    """Everything a session would publish, in reading order: each prompt word for word, then every
    file whose content goes online. Read it before you publish (`projectviewer review <session>`)."""
    start, steps = load(path)
    files = set(start.get("files", {}))
    prompts = 0
    out = [f"{start['title']}  ({start['project']} @ {start['base'][:8]})", ""]
    if start.get("files"):
        out.append("uncommitted at the start: " + ", ".join(sorted(start["files"])))
    for i, st in enumerate(steps, 1):
        if st.get("prompt"):
            prompts += 1
            out.append(f"{i:3}. prompt: {json.dumps(st['prompt'], ensure_ascii=False)}")
        elif st.get("event") == "Stop":
            out.append(f"{i:3}. finished a turn")
        else:
            out.append(f"{i:3}. {st.get('tool') or st.get('event', 'step')} {st.get('file', '')}".rstrip())
        for rel in sorted(st.get("files", {})):
            files.add(rel)
            out.append(f"       saves {rel}")
    out += [
        "",
        f"{len(steps)} steps, {prompts} prompt{'s' * (prompts != 1)}, "
        f"{len(files)} file{'s' * (len(files) != 1)} published:",
    ]
    out += [f"  {rel}" for rel in sorted(files)]
    return "\n".join(out)
