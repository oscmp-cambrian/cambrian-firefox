#!/usr/bin/env bash
set -euo pipefail
[[ ${BUILD_JOBS:-4} =~ ^([1-9]|[1-5][0-9]|6[0-4])$ ]] || { echo 'BUILD_JOBS must be 1..64.' >&2; exit 2; }
[[ ${BUILDER_IMAGE:-} =~ @sha256:[0-9a-f]{64}$ ]] || { echo 'BUILDER_IMAGE must use a digest.' >&2; exit 2; }
cd /build/source
python3 cambrian/scripts/build/toolchain-manifest.py check
# A private sink lets headless tests exercise real decoding and audio output.
XDG_RUNTIME_DIR=$(mktemp -d)
export XDG_RUNTIME_DIR
export PULSE_SERVER="unix:$XDG_RUNTIME_DIR/pulse/native"
pulseaudio --daemonize --exit-idle-time=-1 --log-target=stderr -n \
  --load="module-native-protocol-unix" --load="module-null-sink sink_name=firefox"
trap 'pactl exit || true' EXIT
[[ $(pactl get-default-sink) == firefox ]]
pactl list short sinks
python3 cambrian/desktop/tests/unit/test_launcher.py
python3 cambrian/tests/contracts/test_ci.py
python3 cambrian/tests/contracts/test_package.py
python3 cambrian/tests/contracts/test_docs.py
python3 cambrian/desktop/tests/unit/test_directory_picker.py
./cambrian/scripts/build/build.sh -j"${BUILD_JOBS:-4}"
./mach xpcshell-test netwerk/test/unit/test_host_overrides_pref.js
./mach gtest 'HostOverride.*'
./mach xpcshell-test security/manager/ssl/tests/unit/test_session_resumption.js
./mach xpcshell-test security/manager/ssl/tests/unit/test_ssl_session_cache_pbm_exit.js
./mach mochitest --headless browser/base/content/test/browser-menubar/browser_hostOverrides.js
./mach mochitest --headless browser/components/tabbrowser/test/browser/tabMediaIndicator/
./mach mochitest --headless browser/components/tabbrowser/test/browser/tabs/browser_multiselect_tabs_mute_unmute.js
revision=$(git rev-parse HEAD)
export CAMBRIAN_PACKAGE_OUTPUT="/build/artifacts/CambrianFirefox-162.0.1-${revision:0:12}-linux-x86_64.tar.xz"
./cambrian/scripts/release/package.sh
mkdir /build/package
tar -xJf "$CAMBRIAN_PACKAGE_OUTPUT" -C /build/package
cp /opt/firefox-toolchains/builder.json /build/artifacts/builder.json
cp /build/package/cambrian-firefox/manifest.json /build/artifacts/package-manifest.json
python3 - <<'PYTHON'
import json, os, subprocess
from pathlib import Path
Path('/build/artifacts/build.json').write_text(json.dumps({
    'revision': subprocess.check_output(['git', 'rev-parse', 'HEAD'], text=True).strip(),
    'builder_image': os.environ['BUILDER_IMAGE'],
    'jenkins_build_url': os.environ.get('BUILD_URL'),
    'build_jobs': os.environ.get('BUILD_JOBS', '4'),
}, indent=2) + '\n')
PYTHON
python3 cambrian/scripts/validation/verify-package.py /build/package/cambrian-firefox
cd /build/artifacts
sha256sum "${CAMBRIAN_PACKAGE_OUTPUT##*/}" > "${CAMBRIAN_PACKAGE_OUTPUT##*/}.sha256"
