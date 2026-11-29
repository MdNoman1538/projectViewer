# 2026-11-29: Simulations: real AI sessions, replayed in the hosted demo

## Why

The owner wanted visitors to see what working with projectViewer looks like: what they ask Claude,
and what Claude builds, live on the map. The hosted demo has no server and no AI, so it could only
show a frozen snapshot.

## How

1. **Record** (`projectviewer record <repo> -o session.jsonl --title …`): serves one repository like
   `serve`, and for every Claude Code hook event saves the event (prompt, tool, file) plus the full
   content of every Python file that changed since the last event. Files are compared, not tool inputs,
   so edits made through shell commands are caught too. The start line keeps the commit the session
   began from, and any Python file that already differed from it.
2. **Review** (`projectviewer review session.jsonl`): prints every prompt word for word and every file
   that would be published. Read it before publishing.
3. **Replay** (`export --replay session.jsonl`): clones the project at the start commit, writes each
   step's files and asks the real server what it shows at that moment (world, live changes, diffs,
   sources). A step that changes no file reuses the previous state. As with the rest of the export,
   **the replay is the server's own output, not a second implementation.**
4. **Play**: the page's fetch script plays a session on the visitor's clock (real gaps, squeezed to
   1.2 to 4 s, plus time to read each prompt). It answers the viewer's normal requests with the
   current step's state, and serves the events as they "happen". The viewer only gained the
   **Simulation** menu; a first visit starts the first simulation.

## The two sessions

Both were done by Claude Code in this repository while recording, so they are real work, not mock-ups:
- **A new feature added:** the `review` command above (test first, then the feature, then the docs).
- **A bug fix:** known issue #4, where lowercase SQL was not detected (test first, then the fix).

The prompts were written for the recording to state each task, because the work ran inside one longer
conversation. One unrelated message that reached the hook mid-session was removed from the bug-fix file.

## Privacy

Only the project's Python files are saved, never `.env` or other files. Paths are relative, and there
are no session ids. Tests check all three. Prompts are published as written, which is why `review`
exists.

## Limits

- Only Python files show on the map (issue #8). Edits to other files appear in the activity feed only.
- A session's start commit must be on GitHub before `demo/build.sh`, which clones from there.
