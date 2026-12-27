# Native Firefox builds in Jenkins

## Jobs and prerequisites

Create two **Pipeline from SCM** jobs for
`https://github.com/oscmp-cambrian/cambrian-firefox.git`, selecting the reviewed
branch. **Disable lightweight checkout**: Jenkins Git lightweight retrieval
can fetch the full upstream history despite shallow-clone options. Use
`Jenkinsfile.build-image` for the image producer and `Jenkinsfile` for
the browser. Configure Git shallow clone depth 1 and a 60-minute clone timeout:
Firefox is a large repository. Use the existing GitHub read credential, not a
new credential invented by this project. Pipeline scripts remain sandboxed.

The existing `docker-build-agent` needs Bash 4.4+, Git 2.30+, Docker CLI and its configured
Docker daemon. The controller performs no native builds. Docker must support
Linux amd64 containers and have verified HTTPS access to Harbor. No daemon socket
is mounted into the compiler container. A shallow, credential-free Git copy and artifacts travel through `docker cp`,
including when Docker is remote. The compiler container checks out that exact
commit to populate both source files and the Git index; it does not depend on
worktree links or an archive paired with an empty index. Each compiler container mounts a fresh private tmpfs over
`/opt/firefox-toolchains/srcdirs` for checkout-specific Python environments.
This lets Mach replace virtualenv directories without renaming directories
inherited from a lower image layer. The toolchains stay in the pinned image.
The compiler runs as the
image's unprivileged `builder` user; a short root `chown` prepares copied source.

Use trusted owner-controlled source jobs. Do not expose Harbor credentials or
this Docker-capable worker to untrusted/fork Jenkinsfiles. Change-request jobs
and automatic branch indexing do not publish or compile; reviewed builds must
be manually started. Build #1 always registers parameters and exits, including
when job parameters were provisioned beforehand. Publication requires a
subsequent manual build. No shared-library pin, Dokku deployment, production
bootstrap, or new registry scanning policy is introduced.

Allow several GB for the builder, plus source, Git checkout, temporary source
transfer and native object output. For the first setup of both jobs, budget
80–100 GB free across the controller,
worker, Docker build cache and registry; fewer files are needed on subsequent
browser-only runs. Use a worker with 4 CPUs and adequate RAM/swap; tune
`BUILD_JOBS` for the host. Builds can take over an hour. The eight-hour timeout includes compilation and tests. The compiler
container and its source/object data are removed on completion/failure; no
unrelated images, volumes, databases or workspaces are pruned. Jenkins keeps
10 build logs and artifacts from the last 3 builds. Docker layer caches and
Jenkins checkouts remain subject to normal administrator retention.

## Configuration that must be set

These two jobs are new. The Harbor repository is new; it lives in the existing
`cambrian` project. Confirm existing robot access includes it. **No new credential
IDs are required.** Parameters use the Cambrian registry defaults:

| Parameter | Default / purpose |
| --- | --- |
| `CONTAINER_REGISTRY` | `harbor-proxy.oscmp.com` |
| `CONTAINER_REPOSITORY` | `cambrian/cambrian-firefox-builder` (the build environment, not a runnable browser image) |
| `REGISTRY_PUSH_CREDENTIALS_ID` | Producer: `oscmp-harbor-publisher` |
| `CHECK_DOCUMENTATION_ONLY` | Both jobs, false. Select to check the reviewed change and stop before registry access, compilation or publication. |
| `REGISTRY_PULL_CREDENTIALS_ID` | Both jobs: `oscmp-harbor-deployer` |
| `TOOLCHAIN_BASE_DIGEST` | Producer only, blank for a fresh base or an existing compatible digest. |
| `BUILD_IMAGE_ENABLED` | Producer: true; false skips both building and publishing |
| `PUBLISH_IMAGE_ENABLED` | Producer: true; false only tests Docker image construction |
| `BUILDER_IMAGE_DIGEST` | Browser compilation: **required**, blank initially, paste `sha256:...` from the producer's `builder-image.txt` |
| `BUILD_JOBS` | Browser: 4, accepted range 1..64 |

Registry/repository, credential selectors and the digest can also have explicit
job environment defaults; build parameters take precedence. Environment defaults
must be configured in Jenkins, not merely exported in an operator shell. Jenkins
exposes queued parameters in the build environment, so standalone jobs
carry their selected registry, repository, credential IDs and digest forward
when the form is refreshed. Build toggles and parallelism return to their source
defaults. Inspect the form and effective values after job recreation or a source
change; explicitly supply all lab overrides when qualifying a new job. This
native job does not use the web consumers' shared library or its
multibranch-params integration.

For lab validation, preconfigure/pass `CONTAINER_REGISTRY=registry.cambrian.test`,
`CONTAINER_REPOSITORY=cambrian/cambrian-firefox-builder`, and credential selectors
`lab-harbor-publisher` / `lab-harbor-puller`. Inspect the logged effective target
before any publish. Never alias the production hostname to the lab. Registry
trust belongs to the Docker daemon; bootstrap downloads use normal verified TLS.
No production credentials or private lab CA are baked into the builder image.

## Documentation before registry access

After the parameter and trigger guards, both manual pipelines run
`bash cambrian/scripts/validation/check-docs.sh --jenkins`. The initial registration run
performs no check. After upgrading an existing job, use a registration-only
run before relying on the new checkbox. For a quick review, choose **Build with Parameters**,
confirm the lab settings, select **CHECK_DOCUMENTATION_ONLY** and start
the job. No builder digest is needed in that mode. Confirm the console
names both revisions, reports a successful documentation check and stops
without a registry login, image operation or compilation. A failed check
must stop both modes. The checkbox resets to false. A green documentation
run supplies no native or artifact evidence. Always identify the actual
build number when retrieving packages.

The worker must have Git read access to the configured fork `origin`
outside Jenkins' checkout step. The public fork uses HTTPS. The gate
fetches up to 32 generations of candidate and master history, with a
blob filter in a temporary bare repository. It reads changed documentation
as needed and removes the temporary repository on exit. The regular depth-one
checkout, sparse paths (`/Jenkinsfile*`, `/cambrian/`) and compiler copy can
stay unchanged. No Harbor credential participates in this comparison.

For a feature branch the base is its common ancestor with master. For the
current master tip it is the first parent, covering the full merged change.
A missing base, stale ancestor, inaccessible remote or incomplete docs fails
the job. Check the selected branch and refresh it against master if needed.
Run the [local comparison](../tests/README.md#documentation-checks) before
pushing. A master build alone cannot review a sequence of separate direct
commits. Run the branch check before integration.

## Publish once, build repeatedly

1. Start the producer manually. Check its effective registry/repository, then
   select both build and publish. It builds from exactly the checked-out Git
   revision, using a source archive (ignored files/secrets are not Docker context).
2. Download `builder-image.txt` from Jenkins artifacts. It contains the repository
   and immutable digest. The tag is `linux-x86_64-<full source SHA>-<build number>`;
   keep the referenced digest in Harbor while jobs use it. Tags describe versions;
   consumers always select the digest.
3. Start the browser job with the same registry/repository and the `sha256:...`
   digest. It pulls the prebuilt image, verifies compatibility and builds native
   C++/Rust from the selected branch. It never runs `docker build` or `apt`.
4. Download `CambrianFirefox-162.0.1-<revision>-linux-x86_64.tar.xz` and its `.sha256`
   from Jenkins artifacts. In the download directory run `sha256sum -c <file>.sha256`,
   then `tar -xJf <file>.tar.xz` and `./cambrian-firefox/firefox`.
   **No login required** for the desktop browser; Jenkins artifact access uses
   your normal Jenkins account. Desktop GTK libraries are still required on the
   machine running the extracted browser.

The producer uses a digest-pinned Ubuntu 24.04 base. Ubuntu packages update when
that image job is rebuilt; package repositories are not snapshot-pinned, so the
same source is not a promise of bit-for-bit identical images. Mozilla bootstrap
selects tools for this Firefox source. Rust is explicitly installed because the
no-system-changes bootstrap alone skips it (issue #3). A configure pass warms
build dependencies before publishing. The final image excludes the bootstrap
source checkout and native object tree. It retains toolchain state/virtualenvs.

The root Jenkinsfiles load `cambrian/deploy/jenkins/pipeline.groovy`.
The producer uses `cambrian/deploy/docker/` and the installer under
`cambrian/scripts/setup/`. The consumer uses `cambrian/scripts/build/`
with `cambrian/deploy/jenkins/mozconfig`. The package and verification
steps live under `cambrian/scripts/release/` and `cambrian/scripts/validation/`.
After the move, leave the optional base digest blank for the first producer
run. The old builder fingerprint includes the former paths. Use the new
verified digest for subsequent builds.

The compatibility manifest hashes bootstrap, Mach/mozbuild, taskcluster,
configure inputs, Python site/dependency definitions and the CI image definition. Ordinary browser C++/JS edits reuse
the image. A matching source location `/build/source` preserves warmed Mach
virtualenv paths. A change to those inputs stops compilation with instructions
to publish a new builder. For OS security refreshes, review and update the pinned Ubuntu digest, which
invalidates the system-package layer, then rebuild and verify the new digest.
Review toolchain updates through the corresponding source inputs. Rebuilding
unchanged inputs can reuse Docker cache and is not an OS security refresh. Old digest selection is an explicit
rollback of build tooling, not an application deployment rollback. Normal builds
may still access upstream package services when Mach requires additional data;
this is not an offline/reproducible-build guarantee.

## Required validation (Agent/CI)

Before integration, run both actual sandboxed Jenkins jobs in the lab. Record
source SHA, image producer build, immutable image digest, browser build and all
result artifacts. Local mocks alone do not qualify Jenkins CPS, credentials,
remote-Docker transfers or Harbor access.

The consumer runs launcher, builder and picker unit checks, native DNS and
TLS tests, the manager browser test, then packages Firefox 162.0.1.
The extracted browser runs direct, SOCKS4/5 with local and proxy DNS, IPv6
proxy and PAC cases on the parent networking path. The old socket process
was removed in 162. The Directory test binds loopback port 443 in the
isolated build container and uses a disposable CA and NSS databases. The
restart test checks unrelated profiles. The launcher renders a local page for
a screenshot. Any failed command fails the job; successful reports alone do not
override a failed build. `build.json`, `builder.json`, `package-manifest.json`,
JSON reports, Mozilla logs and checksums accompany the archive.

Also check that automatic/PR runs do not publish, malformed digests fail before
registry access, and a toolchain mismatch fails before compilation. Failure paths
must preserve available logs and remove only the task's compiler container and
temporary Git metadata. GUI use on a desktop is optional; production Harbor
publication is an owner action after review, not a prerequisite for lab acceptance.

## Private GitHub releases

After the required checks pass for a new portable browser package, the agent
handles publication and the owner notification. Jenkins retains its normal
artifacts. A builder image, documentation check or failed job does not trigger
a browser release.

1. Check the archive against its checksum and confirm the exact browser
   revision from the build manifest. Check the destination with
   `gh repo view oscmp-cambrian/cambrian-firefox-builds --json nameWithOwner,visibility`.
   Proceed only if the full name matches and visibility is `PRIVATE`. Use that
   explicit repository for every release command.
2. Use the next unused `cambrian-<version>-ubuntu-<number>` tag in the builds
   repository. Preserve previous releases. On retry, reuse a matching release
   after checking its source revision and archive digest. Never overwrite
   different assets. Keep the version index and release metadata in sync.
   For new metadata use `deploy/desktop/releases/<tag>.json` in the destination.
   Leave records in existing tags unchanged.
3. Publish a GitHub Release with the changes, exact source revision, platform
   and archive SHA-256 in the notes. Attach only the portable `.tar.xz` and
   matching `.tar.xz.sha256` as release assets. Keep both files out of Git.
   Leave lab credentials, logs and profiles out of the release.
4. Confirm the release is published and download both assets by tag into
   an empty directory. Compare the checksum file with the original, run
   `sha256sum -c -- *.tar.xz.sha256` there and compare the archive digest with
   the original build. A draft or a successful upload alone is insufficient.
5. In the final reply, tell the owner the build is on the private GitHub
   Releases page. Link the specific tag to its release URL, name the archive,
   give its SHA-256 and point to **Assets**. If any step fails, keep the local
   files, report their paths and describe the actual publication and
   verification status. Never switch to a public destination.

## Validation records

The [Firefox 162 history](testing/firefox-162-validation.md) records the integrated
builder and browser jobs before the documentation gate was introduced.

[PR #7](https://github.com/oscmp-cambrian/cambrian-firefox/pull/7) describes
the historical Firefox 157 pipeline. Record the new source, Jenkins builds,
image digest, manifest, test reports and archive checksum for each revision.

The builder's source revision can differ from the browser's source revision:
compatibility is determined by the recorded toolchain inputs, while each artifact
records both revisions/digests. This allows browser and documentation changes to
reuse a validated image without hiding which source produced either artifact.

## SSH runtime and test server

The image job adds Ubuntu OpenSSH in a final packaging layer. Leave
`TOOLCHAIN_BASE_DIGEST` blank for a full image build. To reuse a previously
verified browser toolchain, select its immutable digest within the configured
repository and set `REGISTRY_PULL_CREDENTIALS_ID` to the read-only credential
(`lab-harbor-puller` in the lab). The producer checks the original toolchain
fingerprint before layering SSH. The original builder.json records the
compiler source. Record the new producer revision and final image digest
separately. Use the final digest for browser builds. Test host keys are
generated per fixture. No server, host keys or test identities ship in the
desktop package. Rebuild without Docker cache when refreshing OS packages.

The native job also runs the tab media and multi-selection suites. Package
verification requires the SSH-enabled builder, a clean disposable builder
account and loopback access for three ephemeral sshd processes. Servers
are test fixtures only. The archive contains the client and library notices.
Rebuild the SSH layer on Ubuntu security updates. Check the extracted
site mute and SSH reports in the build log as well as the existing cases.

The final builder layer includes PulseAudio. Every native job starts its own
per-user daemon with only a native Unix socket and a null sink named firefox.
The sink accepts decoded audio with real playback timing inside the container.
A missing sink fails before the expensive compile. Without it, headless Linux
can report OpenCubeb initialization failure and time out waiting for audio.

## Password, picker and mute regressions

Reuse the verified SSH-enabled image digest when its toolchain inputs match.
The consumer verifies the actual menu picker and SSH draft using local
fixtures. Keep the native Sync filter in the compiled image under review.
Run any password-only server tests on isolated loopback accounts outside the
normal agent home. See the [test guide](../tests/README.md#connection-and-tab-regressions).
Keep prebuilt tools and builder caches for subsequent runs.
