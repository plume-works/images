#!/usr/bin/env bash
# Brings the image up the way a consumer does: with the devcontainer CLI, from a devcontainer.json
# holding the image and the usage doc's privileged-mode snippet (hosted runners have no sysbox).
# The image's metadata label is its interface, and a plain `docker run` would not read it.
# It does not repeat the core systemd image's checks.
# Needs a Docker daemon that sees this machine's /tmp (true on a GitHub runner and wherever the daemon is local).
set -euo pipefail

image="${1:?usage: $0 <image-ref>}"
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
usage_doc="$here/../../docs/usage/devcontainer-base.md"

# renovate: datasource=npm depName=@devcontainers/cli
DEVCONTAINER_CLI_VERSION=0.93.0

devcontainer() {
  # The CLI builds derived images (dev's UID, Features) on the image under test, which exists only
  # in the local image store. A docker-container builder (CI's setup-buildx-action) cannot see it.
  if command -v npx >/dev/null; then
    BUILDX_BUILDER=default npx --yes "@devcontainers/cli@$DEVCONTAINER_CLI_VERSION" "$@"
  else
    BUILDX_BUILDER=default bunx "@devcontainers/cli@$DEVCONTAINER_CLI_VERSION" "$@"
  fi
}
# Checked up front: without either, every devcontainer call exits 127 and the test stops with no message.
if ! command -v npx >/dev/null && ! command -v bunx >/dev/null; then
  echo "FAIL: neither npx nor bunx is on PATH; install Node or Bun to run the devcontainer CLI" >&2
  exit 1
fi

ws=$(mktemp -d "${TMPDIR:-/tmp}/devcontainer-base-smoke.XXXXXX")
mkdir "$ws/.devcontainer"
config="$ws/.devcontainer/devcontainer.json"

devcontainer_ids() { docker ps -aq --filter "label=devcontainer.local_folder=$ws"; }
# The snippet's named volumes, recorded while a container uses them: a failed rebuild removes the
# container but leaves its volumes.
snippet_volumes=""
record_volumes() {
  local ids
  ids=$(devcontainer_ids)
  # shellcheck disable=SC2086 # one ID per word
  [ -z "$ids" ] || snippet_volumes+=" $(docker inspect -f '{{range .Mounts}}{{if eq .Type "volume"}}{{.Name}} {{end}}{{end}}' $ids)"
}
cleanup() {
  local ids
  record_volumes
  ids=$(devcontainer_ids)
  # shellcheck disable=SC2086
  [ -z "$ids" ] || docker rm -f $ids >/dev/null 2>&1 || true
  tr ' ' '\n' <<<"$snippet_volumes" | grep . | sort -u | xargs -r docker volume rm >/dev/null 2>&1 || true
  # The CLI's derived images are named after the workspace folder.
  docker images -q --filter "reference=vsc-$(basename "$ws" | tr '[:upper:]' '[:lower:]')-*" |
    xargs -r docker rmi -f >/dev/null 2>&1 || true
  rm -rf "$ws"
}
trap cleanup EXIT

# pass, fail, and $container: the current container, set by `up`, which fail dumps.
# shellcheck source=images/smoke-lib.sh
source "$here/../smoke-lib.sh"
# Commands run the way an attached editor runs them: through the devcontainer CLI, as the remote user.
in_devcontainer() { devcontainer exec --workspace-folder "$ws" "$@"; }

# Write devcontainer.json: the usage doc's privileged-mode snippet (the jsonc block after its
# `smoke-test: privileged` marker), naming the image under test, plus any extra top-level fields.
write_config() {
  local extra="${1:-}"
  awk '/<!-- smoke-test: privileged -->/ { m = 1; next }
       m && /^```/ { if (in_block) exit; in_block = 1; next }
       in_block' "$usage_doc" |
    sed -E "s|\"image\": *\"[^\"]*\"|\"image\": \"$image\"|" >"$config"
  grep -q "\"image\": \"$image\"" "$config" || fail "no privileged-mode snippet with an image in docs/usage/devcontainer-base.md"
  if [ -n "$extra" ]; then
    sed -i -E '$!b; s|^\}|,'"$extra"'\n}|' "$config"
  fi
}

# Bring the container up, removing an existing one: `up` again is a rebuild.
up() {
  local out status=0 state
  out=$(devcontainer up --workspace-folder "$ws" --remove-existing-container 2>"$ws/up.log" | tail -n1) || status=$?
  container=$(devcontainer_ids | head -n1)
  [ "$status" = 0 ] || { tail -n 40 "$ws/up.log" >&2; fail "devcontainer up failed: $out"; }
  record_volumes
  [ "$(jq -r .outcome <<<"$out")" = success ] || { tail -n 40 "$ws/up.log" >&2; fail "devcontainer up: $out"; }
  [ "$(jq -r .remoteUser <<<"$out")" = dev ] || fail "the remote user is $(jq -r .remoteUser <<<"$out"), not dev"
  state=$(wait_system_running in_devcontainer)
  [ "$state" = running ] || fail "system state after up is '$state', not running"
}

label=$(docker image inspect -f '{{index .Config.Labels "devcontainer.metadata"}}' "$image")
jq -e '. == [{"remoteUser": "dev", "overrideCommand": false,
              "onCreateCommand": "mise install", "postStartCommand": "mise install",
              "customizations": {"vscode": {"extensions": ["anthropic.claude-code"]}}}]' <<<"$label" >/dev/null ||
  fail "the devcontainer metadata label is not exactly remote user, extension, overrideCommand and mise install: $label"
pass "the metadata label carries exactly the remote user, the Claude Code extension, overrideCommand false and mise install"

# Versions of jq unpinned by Renovate: they only have to differ from the image's own and from each other. The
# [env] entry makes the file one mise runs only once trusted, as plain [tools] pins are not.
printf '[env]\nSMOKE = "1"\n[tools]\njq = "1.7.1"\n' >"$ws/mise.toml"
write_config
merged=$(devcontainer read-configuration --workspace-folder "$ws" --include-merged-configuration 2>/dev/null)
jq -e '.mergedConfiguration.customizations.vscode[].extensions | index("anthropic.claude-code")' <<<"$merged" >/dev/null ||
  fail "the merged configuration does not install the Claude Code extension"
pass "the devcontainer CLI reads the Claude Code extension from the image"

up
pass "the devcontainer CLI brings the image up from the usage doc's privileged-mode snippet"

[ "$(in_devcontainer ps -o comm= -p 1)" = systemd ] || fail "PID 1 is not systemd"
pass "systemd is PID 1"

[ "$(in_devcontainer id -un)" = dev ] || fail "commands run as $(in_devcontainer id -un), not dev"
pass "the remote user is dev"

[ "$(in_devcontainer jq --version)" = jq-1.7.1 ] || fail "the workspace's mise.toml tools were not installed on create"
pass "the workspace's mise.toml tools are installed on create and take precedence"

sed -i 's/1\.7\.1/1.8.0/' "$ws/mise.toml"
docker stop -t 60 "$container" >/dev/null
devcontainer up --workspace-folder "$ws" >/dev/null 2>"$ws/up.log" ||
  { tail -n 40 "$ws/up.log" >&2; fail "devcontainer up of the stopped container failed"; }
[ "$(in_devcontainer jq --version)" = jq-1.8.0 ] || fail "a changed mise.toml was not installed at the next start"
pass "a changed mise.toml is installed at the next start of the same container"

[ "$(in_devcontainer printenv CLAUDE_CODE_PLUGIN_PREFER_HTTPS)" = 1 ] || fail "Claude plugins do not prefer HTTPS"
pass "Claude plugins prefer HTTPS"

in_devcontainer docker pull -q hello-world >/dev/null
in_devcontainer docker run --rm hello-world | grep 'Hello from Docker!' >/dev/null || fail "a container did not run"
pass "Docker runs a container"

in_devcontainer bash -c 'echo survives > ~/marker'
up
[ "$(in_devcontainer cat /home/dev/marker)" = survives ] || fail "a file written to home did not survive a rebuild"
pass "a file written to home survives a rebuild"

# A Feature without an entrypoint on top (Features that start daemons clash with systemd).
write_config '"features": {"ghcr.io/devcontainers/features/github-cli:1": {}}'
up
[ "$(in_devcontainer ps -o comm= -p 1)" = systemd ] || fail "PID 1 is not systemd with a Feature on top"
docker inspect -f '{{index .Config.Labels "devcontainer.metadata"}}' "$container" | grep 'github-cli' >/dev/null ||
  fail "the Feature was not applied"
pass "a devcontainer Feature can be added on top and the container still comes up"

echo "devcontainer-base smoke test passed: $image"
