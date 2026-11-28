# 2026-11-28: A hosted demo without a server

## Why

The owner wanted projectViewer on Vercel. The tool itself cannot be hosted: it reads the user's own
files, git history and Claude Code hook events on their machine (design rule 5, local only). What
*can* be hosted is a demo that shows someone what they would get, so they can see it before they
install it.

## How

`projectviewer export <repo> -o site/` starts the real server in-process, asks it every GET the viewer
makes (projects, world, version, commits, changes per commit and for the working copy, the diff of
every file in each change set, the source of every analysed file) and writes each answer to
`demo-data/<key>.json`. **The snapshot is the server's own output, not a second implementation**, so
it cannot drift from what the tool really shows.

The viewer calls `fetch("api/p/<id>/changes?ref=…")`. Static hosts ignore query strings, so the
exported `index.html` gets a 15-line script, placed before the viewer, that rewrites those calls to file
names. The key encoding is defined once in Python (`static_key`) and mirrored in that script.
- **The viewer's source is unchanged**, so CI's "shipped viewer matches source" check still holds.
- **Dead end:** Vercel rewrites with `has` query captures could map `?file=a/b.py` onto a path. But
  whether a captured value that contains `/` is substituted or percent-encoded is not documented, and the
  setup would tie the demo to Vercel. The shim works on any static host.

## Privacy, found by a test

`test_export_never_publishes_local_paths` failed on the first run: `world.repo` holds the absolute
path of the mapped repository. The export now sets it to null, and the viewer then hides "open in
VS Code". `projects[].path` is replaced by the project's name.

## Stable output

The first rebuild differed in `version` (a fingerprint of file mtimes), `generated_at` and
`stats.seconds`. The export now hashes the map itself for the version, uses the newest commit's
date and drops the timings. `make_sample.py` pins the author and dates, so commit SHAs are stable
too. Two consecutive `demo/build.sh` runs were compared with `diff -rq` and were identical;
`test_the_same_project_exports_identical_files` guards this.

## Measured

- Sample bookshop: 34 data files, 1.3 MB site in total (most of it is the viewer bundle).
- Headless Chrome against `python -m http.server`: the map loaded (4 folders, 11 files,
  2 endpoints, 2 tables, 36 % of functions reached by tests, 1 live change). A commit view loaded
  its change set. Every data request returned 200.

## The owner's own projects in the demo

The owner asked for their real projects in the hosted demo, not only the bookshop. They chose
the two that projectViewer can fully map (both Python): Finland-Road-Risk-Intelligence and projectViewer.
PR World is mostly C#, and the learning site is Astro/TypeScript.

- **An exception to "never put details of the projects it is used on" in this repo, decided by the owner.**
  It is limited to their *public* repositories, and it is written into CLAUDE.md.
- `build.sh` exports **fresh clones from GitHub**, not the local working copies. The snapshot can therefore
  only contain what is already published: no uncommitted work, and no paths from the owner's machine.
- **Measured:** 3 projects, 419 data files, 3.9 MB. In headless Chrome, both real projects rendered
  (Road Risk: 30 files, 61 functions, 70 tests; projectViewer: 22 files, 120 functions, 79 tests), and
  the only 404 was the favicon.
- **Found:** old Road Risk commits contain a hard-coded `/Users/…/RoadAccident` database path, from before
  `src/core/paths.py`. It is already in the public history, so the diffs are left as they are: rewriting
  them would misrepresent the history.
- **A snapshot does not update by itself:** run `demo/build.sh` and commit to refresh it.
