# Hosted demo

A read-only snapshot of the viewer for people who want to see projectViewer before installing it.
It shows three projects (switch at the top):
- **Finland-Road-Risk-Intelligence** and **projectViewer**: the owner's own public repositories,
  cloned fresh from GitHub by `build.sh`, so only already-published code and history are included;
- **bookshop**: a made-up sample (`make_sample.py`). The real tool runs on your machine and
maps your own code; a hosted page cannot, so this shows a frozen example instead.

| File | Purpose |
|---|---|
| `make_sample.py` | Writes the sample project and its git history (fixed dates and author, so the output is stable) |
| `build.sh` | Clone the two public repos + write the sample → `projectviewer export` → `site/` |
| `site/` | The static site (committed, generated: never edit by hand) |
| `vercel.json` | Serve `site/` as is, with no build step |

`projectviewer export` asks the real server every question the viewer can ask and saves each answer
as a file. A small script in the exported `index.html` sends the viewer's `api/...` requests to those
files, so any static host works (Vercel, GitHub Pages, `python -m http.server`).

## Simulations: real AI sessions, replayed

The **Simulation** menu replays recorded Claude Code sessions (`sessions/*.jsonl`): the prompt, then
each file Claude edits lighting up on the map, with its changes, as `serve` showed them live.

```bash
projectviewer record . -o demo/sessions/<name>.jsonl --title "A bug fix"   # then work with Claude Code
projectviewer review demo/sessions/<name>.jsonl    # every prompt and file it would publish: read it
```
Only the project's Python files are saved, never local paths. The session's start commit must be on
GitHub (pushed) before `build.sh`, which replays every file in `sessions/`.

## Deploy on Vercel (once)

Vercel → **Add New → Project** → import `projectViewer` → **Root Directory:** `demo` → Deploy.
Vercel serves `site/` as it is, with no build step.

## Update it

```bash
demo/build.sh          # after `npm run build` in viewer/, or a change to make_sample.py
```
Commit `demo/site/` with the change that caused it.
