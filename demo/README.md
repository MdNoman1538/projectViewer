# Hosted demo

A read-only snapshot of the viewer showing a **made-up sample project** (a small bookshop), for
people who want to see projectViewer before installing it. The real tool runs on your machine and
maps your own code; a hosted page cannot, so this shows a frozen example instead.

| File | Purpose |
|---|---|
| `make_sample.py` | Writes the sample project and its git history (fixed dates and author, so the output is stable) |
| `build.sh` | Sample project → `projectviewer export` → `site/` |
| `site/` | The static site (committed, generated: never edit by hand) |
| `vercel.json` | Serve `site/` as is, with no build step |

`projectviewer export` asks the real server every question the viewer can ask and saves each answer
as a file. A small script in the exported `index.html` sends the viewer's `api/...` requests to those
files, so any static host works (Vercel, GitHub Pages, `python -m http.server`).

## Deploy on Vercel (once)

Vercel → **Add New → Project** → import `projectViewer` → **Root Directory:** `demo` → Deploy.
Vercel serves `site/` as it is, with no build step.

## Update it

```bash
demo/build.sh          # after `npm run build` in viewer/, or a change to make_sample.py
```
Commit `demo/site/` with the change that caused it.
