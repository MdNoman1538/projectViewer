#!/usr/bin/env bash
# Rebuild the hosted demo: the made-up sample project -> a static snapshot in demo/site (committed).
# Run after a viewer rebuild (src/projectviewer/web) or a change to make_sample.py.
set -euo pipefail
cd "$(dirname "$0")/.."
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
uv run python demo/make_sample.py "$tmp/bookshop"
uv run projectviewer export "$tmp/bookshop" -o demo/site
