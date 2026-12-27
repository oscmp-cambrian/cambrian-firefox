#!/usr/bin/env bash
# Compare Git trees so sparse checkouts cover Gecko and deletions as well.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../../.."
fail() { echo "Fork documentation: $*" >&2; exit 1; }

scratch=$(mktemp -d)
trap 'rm -rf -- "$scratch"' EXIT
repo=.
case "${1:-}" in
  --base)
    [[ $# == 2 ]] || fail "Supply the base commit of the full change."
    base=$(git rev-parse --verify --end-of-options "$2^{commit}")
    target=$(git write-tree)
    ;;
  --jenkins)
    # The worker can have just one commit. Leave its checkout and shallow
    # boundaries alone. Defer fetching blobs until the document diff.
    target=$(git rev-parse HEAD)
    repo=$scratch/history
    git init -q --bare "$repo"
    git -C "$repo" remote add origin "$(git remote get-url origin)"
    git -C "$repo" fetch -q --no-tags --depth=32 --filter=blob:none \
      origin "$target:refs/heads/candidate" \
      refs/heads/master:refs/heads/fork
    if [[ $(git -C "$repo" rev-parse fork) == "$target" ]]; then
      base=$(git -C "$repo" rev-parse --verify 'candidate^1')
    else
      base=$(git -C "$repo" merge-base fork candidate) ||
        fail "No common base within 32 commits. Update the branch against master and retry."
      [[ $base != "$target" ]] || fail "Candidate is behind master. Recheck the selected revision."
    fi
    ;;
  --snapshot)
    target=
    ;;
  *) fail "Usage: $0 --base REF | --jenkins | --snapshot" ;;
esac

read_doc() {
  if [[ -n $target ]]; then
    git cat-file blob "$target:$1"
  else
    cat "$1"
  fi
}

guide=cambrian/README.md
map=cambrian/docs/fork-changes.md
upgrade=cambrian/docs/development/upgrading.md
tests=cambrian/tests/README.md
hosts=cambrian/docs/features/host-overrides.md
directory=cambrian/docs/features/lab-directory.md
jenkins=cambrian/docs/jenkins-builds.md
mute=cambrian/docs/features/site-mute.md
ssh=cambrian/docs/features/ssh-proxy.md
for doc in cambrian/docs/README.md "$mute" "$ssh" AGENTS.md "$guide" "$map" "$upgrade" "$tests" "$hosts" "$directory" "$jenkins" \
    cambrian/docs/architecture/host-overrides-investigation.md cambrian/docs/testing/host-overrides-validation.md cambrian/docs/testing/firefox-162-validation.md; do
  content=$(read_doc "$doc") || fail "Missing $doc"
  [[ $content =~ [[:alnum:]] ]] || fail "Empty $doc"
done
instructions=$(read_doc AGENTS.md)
[[ $instructions == *'# Cambrian fork maintenance'* && $instructions == *'check-docs.sh'* ]] ||
  fail "Restore the Cambrian maintenance requirements in AGENTS.md."
if [[ -z $target ]]; then
  echo "Fork documentation present (snapshot only)."
  exit 0
fi

echo "Checking fork documentation from $base to $target"
git -C "$repo" diff-tree -r --no-renames --name-only -z "$base" "$target" > "$scratch/files"
declare -A required=()
while IFS= read -r -d '' path; do
  case "$path" in
    "$guide"|"$tests"|cambrian/docs/*.md|README.md) continue ;;
  esac
  case "$path" in
    browser/components/tabbrowser/*|browser/components/sessionstore/*|browser/base/content/nsContextMenu.sys.mjs|browser/modules/URILoadingHelper.sys.mjs|browser/base/content/main-popupset*|cambrian/desktop/tests/integration/site_mute*)
      required[$mute]=1 ;;
    browser/components/customizableui/*|browser/base/content/appmenu-viewcache.inc.xhtml|browser/base/content/socksProxy*|netwerk/base/nsProtocolProxyService.cpp|cambrian/desktop/src/features/lab-directory/ssh|cambrian/desktop/src/features/lab-directory/askpass|cambrian/desktop/src/features/lab-directory/tunnel.py|services/sync/modules/engines/passwords.sys.mjs|third_party/application-services/components/logins/src/sync/engine.rs|cambrian/desktop/tests/integration/ssh_*|cambrian/deploy/docker/Dockerfile.ssh)
      required[$ssh]=1 ;;
  esac
  required[$guide]=1
  required[$map]=1
  case "$path" in
    Jenkinsfile*|cambrian/scripts/*|cambrian/deploy/*) required[$jenkins]=1 ;;
    browser/base/content/labDirectory*|cambrian/desktop/src/features/lab-directory/*|cambrian/desktop/tests/*directory*) required[$directory]=1 ;;
    netwerk/*|security/manager/ssl/*|modules/libpref/*|browser/*[Hh]ostOverride*|\
    browser/base/content/*menubar*|browser/base/content/navigator-toolbox.inc.xhtml|\
    browser/base/content/global-scripts.js|browser/base/jar.mn|browser/themes/shared/urlbar.css|\
    cambrian/desktop/tests/integration/*socks*|cambrian/desktop/tests/integration/host_overrides*|cambrian/desktop/tests/integration/manager_profile*)
      required[$hosts]=1 ;;
    browser/config/version*.txt|config/milestone.txt) required[$upgrade]=1 ;;
  esac
  case "$path" in
    test/*|tests/*|*/test/*|*/tests/*|*/testing/*|testing/*|cambrian/scripts/validation/verify-package.py)
      required[$tests]=1 ;;
  esac
done < "$scratch/files"

if (( ${#required[@]} )); then
  # Limit blob retrieval to required documents. Ignore whitespace-only edits.
  git -C "$repo" diff --no-ext-diff --no-renames -w --ignore-blank-lines --numstat "$base" "$target" \
    -- "${!required[@]}" > "$scratch/docs"
  while IFS=$'\t' read -r added removed path; do
    if [[ $added =~ ^[0-9]+$ && $removed =~ ^[0-9]+$ ]] && (( added > 0 )); then
      unset 'required[$path]'
    fi
  done < "$scratch/docs"
  if (( ${#required[@]} )); then
    printf 'Missing documentation update: %s\n' "${!required[@]}" >&2
    fail "Document the change and its verification, stage the updates and retry."
  fi
fi
echo "Fork documentation check passed. Review accuracy and test evidence separately."
