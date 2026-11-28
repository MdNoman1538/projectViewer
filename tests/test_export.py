"""Static export (hosted demo): the real server's answers written to files the page's shim can find."""

import json
import subprocess

from projectviewer.export import DATA_DIR, SHIM, export_static, static_key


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
    (root / "shop/tax.py").write_text("def rate():\n    return 1\n")
    (root / "shop/cart.py").write_text("from shop.tax import rate\n\ndef total(x):\n    return x * rate()\n")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "feat: cart\n\nChanges:\n- shop/cart.py::total: first version")
    (root / "shop/tax.py").write_text("def rate():\n    return 2\n")  # uncommitted: the live change
    return root


def web(tmp_path):
    w = tmp_path / "web"
    (w / "assets").mkdir(parents=True)
    (w / "index.html").write_text("<html><head><title>v</title></head><body></body></html>")
    (w / "assets/app.js").write_text("// viewer")
    return w


def test_export_writes_every_answer_the_viewer_asks_for(tmp_path):
    root = make_shop(tmp_path)
    out = tmp_path / "site"
    counts = export_static([root], out, web_dir=web(tmp_path))
    data = out / DATA_DIR

    projects = json.loads((data / "projects.json").read_text())
    assert [p["id"] for p in projects] == ["shop"] and counts["projects"] == 1
    p = data / "p" / "shop"
    assert json.loads((p / "world.json").read_text())["nodes"]
    sha = json.loads((p / "commits.json").read_text())[0]["sha"]
    for key in [
        static_key("changes", ref="working"),
        static_key("changes", ref=sha),
        static_key("source", file="shop/cart.py"),
        static_key("diff", ref="working", file="shop/tax.py"),
        static_key("diff", ref=sha, file="shop/cart.py"),
    ]:
        assert (p / f"{key}.json").is_file(), key
    live = json.loads((p / f"{static_key('changes', ref='working')}.json").read_text())
    assert "shop/tax.py" in live["files"]
    assert (out / "assets/app.js").is_file()


def test_export_never_publishes_local_paths(tmp_path):
    root = make_shop(tmp_path)
    out = tmp_path / "site"
    export_static([root], out, web_dir=web(tmp_path))
    for f in (out / DATA_DIR).rglob("*.json"):
        assert str(tmp_path) not in f.read_text(), f


def test_the_same_project_exports_identical_files(tmp_path):
    root = make_shop(tmp_path)
    w = web(tmp_path)
    export_static([root], tmp_path / "a", web_dir=w)
    (root / "shop/tax.py").touch()  # a new mtime alone must not change the snapshot
    export_static([root], tmp_path / "b", web_dir=w)
    files = sorted(f.relative_to(tmp_path / "a") for f in (tmp_path / "a").rglob("*") if f.is_file())
    assert files
    for rel in files:
        assert (tmp_path / "a" / rel).read_bytes() == (tmp_path / "b" / rel).read_bytes(), rel


def test_page_gets_the_fetch_shim_before_the_viewer(tmp_path):
    out = tmp_path / "site"
    export_static([make_shop(tmp_path)], out, web_dir=web(tmp_path))
    html = (out / "index.html").read_text()
    assert html.index(SHIM) < html.index("<title>")


def test_static_keys_are_plain_url_safe_file_names():
    assert static_key("source", file="shop/cart.py") == "source--shop~2fcart.py"
    assert static_key("changes", ref="working") == "changes--working"
    assert static_key("world") == "world"
