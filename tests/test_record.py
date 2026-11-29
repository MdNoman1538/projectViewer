"""Session recording (hosted demo replay): what is saved, and that nothing private is."""

import json
import subprocess
import urllib.request

from projectviewer.export import DATA_DIR, export_static, static_key
from projectviewer.record import Recorder, load, review
from projectviewer.server import make_server


def git(root, *args):
    return subprocess.run(
        ["git", "-C", str(root), "-c", "user.name=T", "-c", "user.email=t@example.com", *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def make_shop(tmp_path):
    root = tmp_path / "shop"
    (root / "shop").mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    (root / "shop/__init__.py").write_text("")
    (root / "shop/cart.py").write_text("def total(x):\n    return x\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "feat: cart")
    return root


def post(srv, ev):
    req = urllib.request.Request(
        f"http://127.0.0.1:{srv.server_address[1]}/api/events",
        data=json.dumps(ev).encode(),
        headers={"X-ProjectViewer": "1", "Content-Type": "application/json"},
    )
    urllib.request.urlopen(req, timeout=5).read()


def record_session(tmp_path, root):
    out = tmp_path / "session.jsonl"
    (root / "shop/draft.py").write_text("X = 1\n")  # uncommitted before the session starts
    rec = Recorder(root, out, title="A new feature added")
    srv = make_server([root], port=0, recorder=rec)
    import threading

    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        post(
            srv, {"hook_event_name": "x", "event": "UserPromptSubmit", "cwd": str(root), "prompt": "add tax"}
        )
        (root / "shop/tax.py").write_text("def rate():\n    return 2\n")
        (root / ".env").write_text("SECRET=1\n")  # not a Python file: never saved
        post(
            srv, {"event": "PostToolUse", "tool": "Write", "file": str(root / "shop/tax.py"), "session": "s1"}
        )
        (root / "shop/cart.py").write_text(
            "from shop.tax import rate\n\ndef total(x):\n    return x * rate()\n"
        )
        post(srv, {"event": "PostToolUse", "tool": "Edit", "file": str(root / "shop/cart.py")})
        post(srv, {"event": "Stop", "cwd": str(root)})
    finally:
        srv.shutdown()
        srv.server_close()
    return out


def test_a_session_saves_prompts_steps_and_changed_python_files_only(tmp_path):
    root = make_shop(tmp_path)
    start, steps = load(record_session(tmp_path, root))
    assert start["title"] == "A new feature added" and start["project"] == "shop"
    assert start["base"] == git(root, "rev-parse", "HEAD")
    assert start["files"] == {"shop/draft.py": "X = 1\n"}
    assert [s["event"] for s in steps] == ["UserPromptSubmit", "PostToolUse", "PostToolUse", "Stop"]
    assert steps[0]["prompt"] == "add tax" and steps[0]["files"] == {}
    assert steps[1]["file"] == "shop/tax.py" and set(steps[1]["files"]) == {"shop/tax.py"}
    assert set(steps[2]["files"]) == {"shop/cart.py"}


def test_a_session_never_contains_local_paths_secrets_or_session_ids(tmp_path):
    root = make_shop(tmp_path)
    text = record_session(tmp_path, root).read_text()
    assert str(tmp_path) not in text
    assert "SECRET" not in text and ".env" not in text
    assert '"session"' not in text


def test_export_turns_a_session_into_a_playable_demo_project(tmp_path):
    root = make_shop(tmp_path)
    session = record_session(tmp_path, root)
    w = tmp_path / "web"
    w.mkdir()
    (w / "index.html").write_text("<html><head></head><body></body></html>")
    out = tmp_path / "site"
    counts = export_static([root], out, web_dir=w, replays=[session])
    data = out / DATA_DIR
    projects = json.loads((data / "projects.json").read_text())
    assert counts["replays"] == 1 and projects[0]["replay"] == "A new feature added"
    rid = projects[0]["id"]
    replay = json.loads((data / "p" / rid / "replay.json").read_text())
    assert [s["event"]["event"] for s in replay["steps"]][0] == "UserPromptSubmit"
    # The prompt step shows the start; each edit step points at a state with that file changed.
    last = replay["steps"][2]["state"]
    live = json.loads(
        (data / "p" / rid / f"s{last}" / f"{static_key('changes', ref='working')}.json").read_text()
    )
    assert {"shop/tax.py", "shop/cart.py"} <= set(live["files"])
    for f in (out / DATA_DIR).rglob("*.json"):
        assert str(tmp_path) not in f.read_text(), f


def test_review_lists_every_prompt_and_file_before_publishing(tmp_path):
    root = make_shop(tmp_path)
    text = review(record_session(tmp_path, root))
    assert "A new feature added" in text and "shop" in text
    assert '"add tax"' in text  # every prompt, word for word
    for rel in ("shop/draft.py", "shop/tax.py", "shop/cart.py"):  # every file that would be published
        assert rel in text
    assert "3 files" in text and "1 prompt" in text
