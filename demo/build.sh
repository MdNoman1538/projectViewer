#!/usr/bin/env bash
# Rebuild the hosted demo (demo/site, committed). Shows, in this order:
#   1. Finland-Road-Risk-Intelligence and 2. projectViewer: the owner's own PUBLIC repositories,
#      cloned fresh from GitHub, so only already-published code and history go in (no local
#      paths, no uncommitted work). The owner chose to show them (see CLAUDE.md, "This repository is public").
#   3. bookshop: the made-up sample from make_sample.py.
#   Plus the Simulation menu: real Claude Code sessions recorded in sessions/ and replayed step by step.
# Run after a viewer rebuild, a change to make_sample.py, or to refresh the two repositories' snapshot.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
for repo in Finland-Road-Risk-Intelligence projectViewer; do
  git clone --quiet "https://github.com/MdNoman1538/$repo.git" "$tmp/$repo"
  echo "$repo @ $(git -C "$tmp/$repo" rev-parse --short HEAD)"
done
uv run python demo/make_sample.py "$tmp/bookshop"
# Simulations (sessions/, see README): replayed against the fresh projectViewer clone. Listed in menu order.
replays=()
for s in new-feature bug-fix; do
  [ -f "demo/sessions/$s.jsonl" ] && replays+=(--replay "demo/sessions/$s.jsonl")
done
uv run projectviewer export "$tmp/Finland-Road-Risk-Intelligence" "$tmp/projectViewer" "$tmp/bookshop" \
  "${replays[@]}" -o demo/site
