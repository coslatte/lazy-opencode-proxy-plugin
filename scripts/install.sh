#!/usr/bin/env sh
set -eu

repo_root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
cd "$repo_root"

if ! command -v uv >/dev/null 2>&1; then
    printf '%s\n' 'uv is required. Install it using https://docs.astral.sh/uv/getting-started/installation/.' >&2
    exit 1
fi

uv sync --locked --all-extras
