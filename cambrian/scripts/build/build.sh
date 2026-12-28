#!/usr/bin/env bash
set -euo pipefail
source_root=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
export MOZCONFIG="${MOZCONFIG:-$source_root/cambrian/deploy/desktop/mozconfig}"
export MOZ_OBJDIR="${MOZ_OBJDIR:-$source_root/obj-cambrian-firefox}"
mozbuild_root=${MOZBUILD_ROOT:-${HOME:?HOME must be set}/.mozbuild}
export PATH="$mozbuild_root/cargo/bin:$PATH"
export RUSTUP_HOME="${RUSTUP_HOME:-$mozbuild_root/rustup-home}"
export CARGO_HOME="${CARGO_HOME:-$mozbuild_root/cargo}"
cd "$source_root"
bash cambrian/scripts/validation/check-docs.sh --snapshot
if [[ -n ${CAMBRIAN_DOCS_BASE:-} ]]; then
  bash cambrian/scripts/validation/check-docs.sh --base "$CAMBRIAN_DOCS_BASE"
fi
exec ./mach build "$@"
