"""Export a read-only snapshot of the viewer as a static site (for a hosted demo, e.g. on Vercel).

    projectviewer export <repo> [<repo> ...] -o site/

Why: the viewer normally talks to `projectviewer serve` on this machine. A hosted demo cannot read
anyone's code, so it shows a frozen snapshot of a sample project instead. The snapshot is the real
server's answers, not a second implementation: this module starts the server in-process, asks it
every GET the viewer can make, and writes each answer to a file.

How the viewer finds the files without changing its code: the exported index.html gets a small
script that redirects the viewer's `fetch("api/...")` calls to `demo-data/<key>.json`. The key
encoding (`static_key`) is shared with that script, so both sides agree on the file names, and any
static host works (no server rewrites needed).

Privacy: the snapshot contains the sample project's code, commits and author names, and nothing else.
Local paths are replaced by the project name. Only export projects you are happy to publish.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import threading
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from projectviewer.server import DEFAULT_WEB_DIR, make_server

DATA_DIR = "demo-data"
_SAFE = re.compile(r"[^A-Za-z0-9._-]")


def static_key(what: str, **params: str) -> str:
    """File name (without .json) for one API answer. Same rule as the page's script (SHIM)."""
    key = what + "".join(f"--{params[k]}" for k in ("ref", "file") if params.get(k))
    return _SAFE.sub(lambda m: f"~{ord(m.group(0)):x}", key)


# Mirrors static_key in the browser. "events" always answers the snapshot's (empty) feed.
SHIM = """<script>
(() => {
  const real = window.fetch.bind(window);
  const safe = (s) => s.replace(/[^A-Za-z0-9._-]/g, (c) => "~" + c.charCodeAt(0).toString(16));
  window.fetch = (input, init) => {
    const u = new URL(typeof input === "string" ? input : input.url, location.href);
    const m = u.pathname.match(/\\/api\\/(?:projects|p\\/([^/]+)\\/(\\w+))$/);
    if (!m) return real(input, init);
    let key = "projects";
    if (m[1]) {
      const q = u.searchParams;
      key = "p/" + safe(decodeURIComponent(m[1])) + "/" +
        safe(m[2] + (m[2] !== "events" && q.get("ref") ? "--" + q.get("ref") : "") + (q.get("file") ? "--" + q.get("file") : ""));
    }
    return real(new URL("__DATA__/" + key + ".json", document.baseURI), init);
  };
})();
</script>""".replace("__DATA__", DATA_DIR)


def _get(base: str, path: str, **query: str):
    url = base + path + ("?" + urllib.parse.urlencode(query) if query else "")
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError:
        return None  # the server refused (e.g. a file outside the change set): leave it out


def export_static(roots: list[Path], out: Path, web_dir: Path | None = None) -> dict:
    """Write the viewer plus a snapshot of every project's answers to `out`. Returns counts."""
    web = Path(web_dir or DEFAULT_WEB_DIR)
    index = web / "index.html"
    if not index.is_file():
        raise FileNotFoundError(f"the viewer is not built: {index}")
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(web, out)
    html = index.read_text(encoding="utf-8")
    (out / "index.html").write_text(html.replace("<head>", "<head>\n    " + SHIM, 1), encoding="utf-8")

    srv = make_server(roots, port=0, web_dir=web)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    data = out / DATA_DIR
    counts = {"files": 0}

    def write(rel: str, obj) -> None:
        f = data / f"{rel}.json"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(obj, separators=(",", ":")), encoding="utf-8")
        counts["files"] += 1

    try:
        projects = _get(base, "/api/projects")
        for p in projects:
            pid = p["id"]
            api = f"/api/p/{urllib.parse.quote(pid)}"
            pre = f"p/{static_key(pid)}/"
            commits = _get(base, f"{api}/commits") or []
            world = _get(base, f"{api}/world")
            # A stable snapshot: the same sample project exports byte-identical files. The live
            # version is a fingerprint of file mtimes; here it is a hash of the map itself.
            version = hashlib.sha256(
                json.dumps([world["nodes"], world["edges"]], sort_keys=True).encode()
            ).hexdigest()[:16]
            world.update(
                repo=None,  # the local path; the viewer then hides "open in VS Code"
                version=version,
                generated_at=commits[0]["date"] if commits else None,
            )
            world.get("stats", {}).pop("seconds", None)  # timings differ on every run
            p.update(path=p["name"], version=version, last_change=0, last_activity=0)  # no local path
            write(pre + "world", world)
            write(pre + "version", {"version": version})
            write(pre + "events", [])
            write(pre + "commits", commits)
            for rel in sorted({n["file"] for n in world["nodes"] if n.get("file")}):
                src = _get(base, f"{api}/source", file=rel)
                if src is not None:
                    write(pre + static_key("source", file=rel), src)
            for ref in ["working"] + [c["sha"] for c in commits]:
                cs = _get(base, f"{api}/changes", ref=ref)
                if cs is None:
                    continue
                write(pre + static_key("changes", ref=ref), cs)
                for rel in cs.get("files", []):
                    d = _get(base, f"{api}/diff", ref=ref, file=rel)
                    if d is not None:
                        write(pre + static_key("diff", ref=ref, file=rel), d)
        write("projects", projects)
        counts["projects"] = len(projects)
    finally:
        srv.shutdown()
        srv.server_close()
    return counts
