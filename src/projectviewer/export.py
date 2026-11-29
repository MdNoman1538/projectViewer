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
import subprocess
import tempfile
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


# Mirrors static_key in the browser. "events" answers the snapshot's (empty) feed, except for a
# simulation: a recorded session (export_replay) played on the visitor's clock. While one plays, its
# project answers with the state of the current step, and its events appear as they happen.
# window.__pv lets the viewer list the simulations and start one.
SHIM = """<script>
(() => {
  const real = window.fetch.bind(window);
  const safe = (s) => s.replace(/[^A-Za-z0-9._-]/g, (c) => "~" + c.charCodeAt(0).toString(16));
  const url = (key) => new URL("__DATA__/" + key + ".json", document.baseURI);
  const reply = (obj) => new Response(JSON.stringify(obj), { headers: { "Content-Type": "application/json" } });
  const sims = {};
  let playing = null; // { id, t0 }
  const ready = real(url("projects")).then((r) => r.json()).then(async (ps) => {
    for (const p of ps) if (p.replay) sims[p.id] = await (await real(url("p/" + safe(p.id) + "/replay"))).json();
    return ps;
  });
  // Steps done so far: [{ ...event, at }] (all of them, without times, when not playing).
  const done = (id) => {
    const r = sims[id];
    if (!playing || playing.id !== id) return { k: r.steps.length - 1, events: [] };
    const now = Date.now();
    let at = playing.t0, k = -1;
    const events = [];
    for (const s of r.steps) {
      at += s.ms;
      if (at > now) break;
      k += 1;
      events.push({ ...s.event, at });
      at += s.hold || 0;
    }
    return { k, events };
  };
  const stateOf = (id) => {
    const { k } = done(id);
    return k < 0 ? 0 : sims[id].steps[k].state;
  };
  window.__pv = {
    ready: ready.then(() => Object.values(sims).map((r) => ({ id: r.id, title: r.title }))),
    play: (id) => {
      if (sims[id]) playing = { id, t0: Date.now() };
    },
  };
  const simAnswer = (id, what, q) => {
    const r = sims[id];
    const st = stateOf(id);
    const pre = "p/" + safe(id) + "/";
    const file = q.get("file");
    if (what === "version") return reply({ version: r.states[st].version });
    if (what === "events") {
      const since = Number(q.get("since") || 0);
      return reply(done(id).events.filter((e) => e.at > since));
    }
    if (what === "world") return real(url(pre + "s" + st + "/world"));
    if (what === "source" && file) {
      let j = st;
      while (j > 0 && !r.states[j].sources.includes(file)) j -= 1;
      return real(url(pre + "s" + j + "/" + safe("source--" + file)));
    }
    if ((what === "changes" || what === "diff") && q.get("ref") === "working")
      return real(url(pre + "s" + st + "/" + safe(what + "--working" + (file ? "--" + file : ""))));
    return real(url(pre + safe(what)));
  };
  window.fetch = async (input, init) => {
    const u = new URL(typeof input === "string" ? input : input.url, location.href);
    const m = u.pathname.match(/\\/api\\/(?:projects|p\\/([^/]+)\\/(\\w+))$/);
    if (!m) return real(input, init);
    const q = u.searchParams;
    if (!m[1]) {
      const ps = await ready;
      return reply(ps.map((p) => {
        if (!sims[p.id]) return p;
        const evs = done(p.id).events;
        const last = evs.length ? evs[evs.length - 1].at : 0;
        return { ...p, version: sims[p.id].states[stateOf(p.id)].version, last_change: last, last_activity: last };
      }));
    }
    const id = decodeURIComponent(m[1]);
    await ready;
    if (sims[id]) return simAnswer(id, m[2], q);
    const key = "p/" + safe(id) + "/" +
      safe(m[2] + (m[2] !== "events" && q.get("ref") ? "--" + q.get("ref") : "") + (q.get("file") ? "--" + q.get("file") : ""));
    return real(url(key), init);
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


def _stable(world: dict, commits: list) -> str:
    """Make a world reproducible (no local path, no timings) and return its content version."""
    version = hashlib.sha256(
        json.dumps([world["nodes"], world["edges"]], sort_keys=True).encode()
    ).hexdigest()[:16]
    world.update(
        repo=None,  # the local path; the viewer then hides "open in VS Code"
        version=version,
        generated_at=commits[0]["date"] if commits else None,
    )
    world.get("stats", {}).pop("seconds", None)  # timings differ on every run
    return version


# Replay pacing: real gaps between steps, squeezed into a range a visitor can follow.
STEP_MS = (1200, 4000)
PROMPT_MS = 3500  # extra time to read a prompt before Claude starts on it


def export_replay(session: Path, roots: list[Path], write, web: Path) -> dict:
    """Snapshot every step of a recorded session (record.py) as its own demo project.

    The project is rebuilt in a temporary clone at the commit the session started from, then each
    step's files are written and the real server is asked what it shows at that moment. Steps that
    change no file (a prompt, "finished") reuse the previous state. Returns the projects.json entry.
    """
    from projectviewer.record import load

    start, steps = load(session)
    src = next((r for r in roots if Path(r).resolve().name == start["project"]), None)
    if src is None:
        raise ValueError(f"{session}: export its project too ({start['project']})")
    rid = f"{start['project']}-{Path(session).stem}"
    pre = f"p/{static_key(rid)}/"
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / start["project"]
        subprocess.run(["git", "clone", "-q", str(Path(src).resolve()), str(root)], check=True)
        if subprocess.run(["git", "-C", str(root), "checkout", "-q", start["base"]]).returncode:
            raise ValueError(f"{session}: commit {start['base'][:8]} is not in {src} (push it first)")
        srv = make_server([root], port=0, web_dir=web, ids=[rid])
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{srv.server_address[1]}"
        api = f"/api/p/{urllib.parse.quote(rid)}"
        commits = _get(base, f"{api}/commits") or []
        states: list[dict] = []

        def snapshot(files: dict, first: bool) -> None:
            for rel, text in files.items():
                f = root / rel
                if text is None:
                    f.unlink(missing_ok=True)
                else:
                    f.parent.mkdir(parents=True, exist_ok=True)
                    f.write_text(text, encoding="utf-8")
            k = len(states)
            at = f"{pre}s{k}/"
            world = _get(base, f"{api}/world")
            version = _stable(world, commits)
            write(at + "world", world)
            cs = _get(base, f"{api}/changes", ref="working") or {"files": []}
            write(at + static_key("changes", ref="working"), cs)
            for rel in cs.get("files", []):
                d = _get(base, f"{api}/diff", ref="working", file=rel)
                if d is not None:
                    write(at + static_key("diff", ref="working", file=rel), d)
            touched = sorted({n["file"] for n in world["nodes"] if n.get("file")}) if first else sorted(files)
            for rel in touched:
                got = _get(base, f"{api}/source", file=rel)
                if got is not None:
                    write(at + static_key("source", file=rel), got)
            states.append({"version": version, "sources": touched})

        try:
            snapshot(start.get("files", {}), first=True)
            plan, last = [], None  # the first step comes shortly after the replay starts
            for st in steps:
                if st.get("files"):
                    snapshot(st["files"], first=False)
                gap = STEP_MS[0] if last is None else max(STEP_MS[0], min(STEP_MS[1], st["at"] - last))
                last = st["at"]
                ev = {k: st[k] for k in ("event", "tool", "file", "prompt") if st.get(k)}
                plan.append({"ms": gap, "state": len(states) - 1, "event": ev})
                if st.get("event") == "UserPromptSubmit":
                    plan[-1]["hold"] = PROMPT_MS
            write(pre + "commits", commits)
            write(pre + "events", [])
            write(pre + "replay", {"id": rid, "title": start["title"], "states": states, "steps": plan})
        finally:
            srv.shutdown()
            srv.server_close()
    name = f"{start['project']} · {start['title']}"
    return {
        "id": rid,
        "name": name,
        "path": name,
        "version": states[-1]["version"],
        "last_change": 0,
        "last_activity": 0,
        "replay": start["title"],
    }


def export_static(
    roots: list[Path], out: Path, web_dir: Path | None = None, replays: list[Path] | None = None
) -> dict:
    """Write the viewer plus a snapshot of every project's answers to `out`. Returns counts.

    Each recorded session in `replays` becomes an extra project the demo plays step by step."""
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
            version = _stable(world, commits)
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
        played = [export_replay(Path(s), roots, write, web) for s in replays or []]
        write("projects", played + projects)  # the simulations first: the demo opens on one
        counts["projects"] = len(projects)
        counts["replays"] = len(played)
    finally:
        srv.shutdown()
        srv.server_close()
    return counts
