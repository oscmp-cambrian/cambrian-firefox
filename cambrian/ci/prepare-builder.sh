#!/usr/bin/env bash
set -euo pipefail
output="$IMAGE_REPOSITORY:$IMAGE_TAG"
if [[ -n $BASE_DIGEST ]]; then
  base="$IMAGE_REPOSITORY@$BASE_DIGEST"
  docker pull "$base"
  git archive HEAD python/mozboot python/mach python/mozbuild taskcluster \
    build/moz.configure python/sites third_party/python moz.configure cambrian/ci |
    docker run --rm --network none -i "$base" bash -ec \
      'tar xf - && python3 cambrian/ci/toolchain-manifest.py check'
else
  base="$output-toolchains"
  git archive HEAD | docker build --platform linux/amd64 --progress plain \
    --build-arg SOURCE_REVISION="$SOURCE_REVISION" \
    -f cambrian/ci/Dockerfile -t "$base" -
  trap 'docker image rm "$base"' EXIT
fi
docker build --platform linux/amd64 --progress plain --build-arg BASE="$base" \
  --build-arg SOURCE_REVISION="$SOURCE_REVISION" -t "$output" - < cambrian/ci/Dockerfile.ssh
