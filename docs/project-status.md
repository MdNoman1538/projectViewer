# Project Status

**As of:** 2026-11-23 · **Phase:** 3 (changes) mostly done; 4 (service) partly; **agent-ready distribution done** (ADR-0008). **Python projects only.**

## What exists

| Part | File | What it does |
|---|---|---|
| Pass 1: per-file facts | `src/projectviewer/analyzers/python/extract.py` | Definitions, imports (incl. relative), call chains, simple variable/attribute types, return/yield types (for pytest fixtures), FastAPI routes, SQL table references. Pure, so cacheable and parallelisable. |
| Pass 2: linking | `src/projectviewer/analyzers/python/resolve.py` | Resolves imports (incl. re-exports via `__init__.py`, src-layout names), `self`, inheritance, type inference (constructors, annotations, return types, module globals, pytest fixtures). Classifies every call as linked / external / builtin / unresolved. |
| Cache | `src/projectviewer/cache.py` | Content-addressed per-file cache in `~/.cache/projectviewer`, written atomically |
| Mapper | `src/projectviewer/analyzers/python/mapper.py` | File discovery (git-aware), parallel parsing for ≥64 cache misses with serial fallback, world assembly |
| CLI | `src/projectviewer/cli.py` | `map`, `serve`, `add`, `remove`, `list`, `export` |
| Static export / hosted demo | `src/projectviewer/export.py`, `demo/` | `projectviewer export` saves the real server's answers as files plus a fetch shim in `index.html`, so the viewer runs on any static host. `demo/` holds a made-up bookshop sample and its committed snapshot, deployed on Vercel (root directory `demo`). Byte-identical on rebuild. |
| Change sets | `src/projectviewer/changes.py` | Commit vs parent, or working copy vs HEAD: changed / new / moved (git -M, plus plain `mv` by content similarity) / removed, upstream and downstream impact (4 steps), change notes from commit messages, per-file diffs |
| Projects | `src/projectviewer/registry.py` | Subscribed projects in `~/.config/projectviewer/projects.json` |
| Tests | `tests/` | 34 Python tests (cartographer + server) on small made-up fixture projects |
| Server | `src/projectviewer/server.py` | `projectviewer serve <repo>`: world API (gzip, ETag), live version fingerprint, source access limited to the repo's analysed files, static viewer; binds to 127.0.0.1 |
| Onboarding | `src/projectviewer/onboard.py` | `setup` (subscribe + checklist, optional hook), `doctor` (every requirement with its fix), `unhook`. Settings are merged (backup, atomic write, broken files refused) |
| Claude Code plugin | `plugin/`, `.claude-plugin/marketplace.json` | Skills `setup` and `use`; the AI activity hook, guarded so it can never block Claude. Installed with `/plugin install projectviewer --marketplace MdNoman1538/projectViewer` |
| Shipped viewer | `src/projectviewer/web/` | The built viewer inside the Python package: `uv tool install git+…` needs no Node.js. CI fails if it differs from `viewer/` source |
| Viewer | `viewer/` | React + deck.gl, **one folder level at a time** (ADR-0006): blocks = folders/files/classes/functions, size and height = number of functions, 2.5D city or 2D map, lenses (Architecture, Tests, Data, API), selection with callers/callees and source, search, live updates, open in VS Code, shareable URL state. 13 unit tests for tree/layout/model logic; built in CI. |

## Accuracy

- **On a real private project (checked by hand):** 13/13 known links found, with sensible certainty labels:
  - endpoint→handler `proven`
  - API→service through a module-level instance `inferred`
  - table reads/writes `pattern`
  - test→code through a pytest fixture `inferred`
- **On projectViewer itself:** 106 calls linked, 112 unresolved (49%), 84 to libraries, 138 builtin. Main real cause: calls to **nested functions** (not yet registered). Most of the rest are builtin methods on untyped values. Only 39 unresolved calls share a name with a project function. See the devlog.

## Performance

Apple M3 (8 cores), Python 3.12, best of N runs.

| Case | Time | Notes |
|---|---|---|
| projectViewer itself (10 files), no cache / warm | **45 ms / 18 ms** | `uv run projectviewer map .` |
| pandas 3.1.1 source (1,440 files, 30,954 functions, 76,288 links), serial, no cache | 11.9 s | parsing 11.8 s |
| pandas, **parallel**, no cache | **4.3 s** | 8 worker processes; parsing 3.2 s |
| pandas, **warm cache** | **1.6 s** | 0.9 s re-reading 1,440 cache entries + 0.9 s linking |
| pandas, **1 file edited** | **1.65 s** | 1 cache miss |

## Reused from PR World v5 (to be moved over in later phases)

| v5 part | Plan |
|---|---|
| `viewer2/` (React + deck.gl, ~3,200 lines) | Phase 2: move over; remove bank, AI-review and people/roles parts; adapt to `project-world/1` |
| `agents/world_diff.py` (153 lines, language-neutral) | Phase 3: move over almost unchanged |
| Roslyn Cartographer, simulation, AI reviewer, server roles/sign-off | Dropped |

## Known issues and limits

| # | Issue | Plan |
|---|---|---|
| 1 | The pandas world is **31 MB** of JSON, too much for the browser at once | Phase 2: compressed transport + load each group on demand |
| 2 | Linking (pass 2) re-runs over the whole project, ~0.9 s on pandas | Phase 4: keep facts in memory in the service; re-link incrementally if needed |
| 3 | The warm path re-reads every cache entry (~0.9 s on pandas) | Phase 4: in-memory facts; skip unchanged files by mtime + size (like git's index) |
| 4 | ✅ Lowercase SQL is now found when the whole string is a statement (`select * from orders`), not a sentence. Still: SQL inside test fixtures and registered DataFrames show up as tables. | Accepted; certainty is `pattern` |
| 5 | Imports inside functions are treated as module-wide | Accepted approximation |
| 6 | ✅ Fixed in PR #3: nested functions are registered (LOCAL), literal-typed values count as builtin, and "% linked" counts only project-looking calls | Done |
| 8 | **Python only.** Projects in other languages get live changes and the activity feed, but an almost empty map | Planned: language-neutral analysers behind the world format (ADR-0002) |
| 7 | Parallel parsing fails when called from stdin/REPL on macOS ("spawn") | Handled: automatic fallback to serial |
