# No USER line: GitHub Actions job containers expect root.
FROM ubuntu:26.04@sha256:a8417def3fc37c2d8cf513fe69ef871d415a45a27847779fae461c5047710edd

SHELL ["/bin/bash", "-o", "pipefail", "-c"]

# Ubuntu's packages come from a dated snapshot of its archive (ADR 0022), set in apt's config so every later
# `apt-get update`, here and in child images, uses it. The base image has no CA certificates yet, so this first
# step skips TLS peer checks for the snapshot host; apt still checks the archive's signatures and hashes.
# --error-on=any: apt otherwise ignores a failed index download and installs from what it already has.
# renovate: datasource=custom.ubuntu-snapshot depName=ubuntu-snapshot versioning=regex:^(?<major>\d{8})T(?<minor>\d{6})Z$
ARG UBUNTU_SNAPSHOT_VERSION=20261219T135610Z
# jq and btop are interactive conveniences outside the admission rule below. tmux: the Coder template image runs
# its agent services inside it (ADR 0015).
RUN echo "APT::Snapshot \"${UBUNTU_SNAPSHOT_VERSION}\";" > /etc/apt/apt.conf.d/50snapshot \
 && no_ca=Acquire::https::snapshot.ubuntu.com::Verify-Peer=false \
 && apt-get update --error-on=any -o "$no_ca" \
 && apt-get install -y --no-install-recommends -o "$no_ca" btop ca-certificates curl git gnupg jq sudo tmux unzip xz-utils \
 && rm -rf /var/lib/apt/lists/*

# The base image's user `ubuntu` holds UID 1000.
RUN userdel --remove ubuntu \
 && useradd --create-home --uid 1000 --user-group --shell /bin/bash dev \
 && echo 'dev ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/dev \
 && chmod 0440 /etc/sudoers.d/dev

# GitHub CLI from the release tarball: the apt repository keeps only the newest version, so it cannot be pinned.
# renovate: datasource=github-releases depName=cli/cli extractVersion=^v(?<version>.+)$
ARG GH_VERSION=2.108.0
RUN a=$(dpkg --print-architecture); f="gh_${GH_VERSION}_linux_$a.tar.gz"; d=$(mktemp -d) \
 && base="https://github.com/cli/cli/releases/download/v${GH_VERSION}" \
 && curl -fsSL "$base/$f" -o "$d/$f" \
 && sum=$(curl -fsSL "$base/gh_${GH_VERSION}_checksums.txt" | grep " $f\$" | cut -d' ' -f1) \
 && echo "${sum:?no checksum for $f}  $d/$f" | sha256sum -c - \
 && tar -xzf "$d/$f" -C "$d" \
 && install -m0755 "$d/gh_${GH_VERSION}_linux_$a/bin/gh" /usr/local/bin/gh \
 && install -d /usr/local/share/man/man1 \
 && cp "$d/gh_${GH_VERSION}_linux_$a/share/man/man1/"* /usr/local/share/man/man1/ \
 && rm -rf "$d"

# git authenticates to GitHub wherever GH_TOKEN or GITHUB_TOKEN is set. The empty entry clears any helper
# inherited from elsewhere.
RUN for host in github.com gist.github.com; do \
      git config --system "credential.https://$host.helper" '' \
   && git config --system --add "credential.https://$host.helper" '!/usr/local/bin/gh auth git-credential'; \
    done

# --- Tools ------------------------------------------------------------------------------------------------
# Only what the images themselves need, plus interactive conveniences; a repository's toolchains come from its
# mise.toml (ADR 0025). Everything lands in /usr/local or /opt, never under a home directory: a home volume is
# filled from the image only once, so anything installed there would freeze at that day's version (ADR 0012).

# Git LFS from the release tarball, newer than Ubuntu's.
# renovate: datasource=github-releases depName=git-lfs/git-lfs extractVersion=^v(?<version>.+)$
ARG GIT_LFS_VERSION=3.8.1
RUN a=$(dpkg --print-architecture); f="git-lfs-linux-$a-v${GIT_LFS_VERSION}.tar.gz"; d=$(mktemp -d) \
 && base="https://github.com/git-lfs/git-lfs/releases/download/v${GIT_LFS_VERSION}" \
 && curl -fsSL "$base/$f" -o "$d/$f" \
 && sum=$(curl -fsSL "$base/sha256sums.asc" | grep " \*$f\$" | cut -d' ' -f1) \
 && echo "${sum:?no checksum for $f}  $d/$f" | sha256sum -c - \
 && tar -xzf "$d/$f" -C "$d" \
 && install -m0755 "$d/git-lfs-${GIT_LFS_VERSION}/git-lfs" /usr/local/bin/git-lfs \
 && git lfs install --system --skip-repo \
 && rm -rf "$d"

# Python for the images' own scripts, which use the standard library only.
RUN apt-get update --error-on=any \
 && apt-get install -y --no-install-recommends python3 python-is-python3 \
 && rm -rf /var/lib/apt/lists/*

# fish from upstream, newer than Ubuntu's. bash stays dev's shell.
# renovate: datasource=github-releases depName=fish-shell/fish-shell
ARG FISH_VERSION=4.9.3
RUN d=$(mktemp -d) \
 && curl -fsSL "https://github.com/fish-shell/fish-shell/releases/download/${FISH_VERSION}/fish-${FISH_VERSION}-linux-$(uname -m).tar.xz" -o "$d/fish.tar.xz" \
 && tar -xJf "$d/fish.tar.xz" -C /usr/local/bin fish \
 && echo /usr/local/bin/fish >> /etc/shells \
 && rm -rf "$d"

# mise installs a repository's tools from its mise.toml (ADR 0025). Its data sits at one absolute path in dev's
# home, so every user, and root in a CI job whose HOME GitHub points elsewhere, shares the same shims. The shims
# come first on PATH everywhere the no-self-update variables below are set; sudo's secure_path leaves them out,
# so commands run under sudo use the image's own tools.
# mise refuses self-update while /usr/local/lib/mise/.disable-self-update exists beside its binary (ADR 0013),
# and the setting stops it advising an update it cannot do.
# renovate: datasource=github-releases depName=jdx/mise extractVersion=^v(?<version>.+)$
ARG MISE_VERSION=2026.12.10
RUN case "$(uname -m)" in x86_64) p=x64 ;; aarch64) p=arm64 ;; esac; f="mise-v${MISE_VERSION}-linux-$p-musl"; d=$(mktemp -d) \
 && base="https://github.com/jdx/mise/releases/download/v${MISE_VERSION}" \
 && curl -fsSL "$base/$f" -o "$d/$f" \
 && sum=$(curl -fsSL "$base/SHASUMS256.txt" | grep " \./$f\$" | cut -d' ' -f1) \
 && echo "${sum:?no checksum for $f}  $d/$f" | sha256sum -c - \
 && install -m0755 "$d/$f" /usr/local/bin/mise \
 && install -d /usr/local/lib/mise /etc/mise \
 && touch /usr/local/lib/mise/.disable-self-update \
 && printf '[settings]\ndisable_update_warning = true\n' > /etc/mise/config.toml \
 && rm -rf "$d"
ENV MISE_DATA_DIR=/home/dev/.local/share/mise
ENV PATH=$MISE_DATA_DIR/shims:$PATH
# /etc/environment takes no variable references, so its PATH gets the shims spelled out; environment.d expands
# the literal ${PATH}.
# hadolint ignore=SC2016
RUN sed -i "s|^PATH=\"|PATH=\"$MISE_DATA_DIR/shims:|" /etc/environment \
 && grep -q "^PATH=\"$MISE_DATA_DIR/shims:" /etc/environment \
 && echo "MISE_DATA_DIR=$MISE_DATA_DIR" >> /etc/environment \
 && install -d /etc/environment.d \
 && printf 'MISE_DATA_DIR=%s\nPATH=%s/shims:${PATH}\n' "$MISE_DATA_DIR" "$MISE_DATA_DIR" \
      > /etc/environment.d/50-mise.conf

# --- Agent CLIs -------------------------------------------------------------------------------------------
# Installed bare: no settings, plugins, skills, MCP servers or credentials. Turning self-updating off is part
# of installing them, not configuration.

# Claude Code: the official installer puts it under ~/.local, and the npm package needs Node.js.
# The keyfile may hold more keys than the pinned one, and gpg --verify accepts a good signature from any of
# them, so the signer is checked: the last field of the VALIDSIG status line is the signing key's primary
# fingerprint, whether the primary key or a subkey made the signature.
# renovate: datasource=npm depName=@anthropic-ai/claude-code
ARG CLAUDE_CODE_VERSION=2.1.351
RUN case "$(uname -m)" in x86_64) p=linux-x64 ;; aarch64) p=linux-arm64 ;; esac; d=$(mktemp -d) \
 && fpr=31DDDE24DDFAB679F42D7BD2BAA929FF1A7ECACE \
 && base="https://downloads.claude.ai/claude-code-releases/${CLAUDE_CODE_VERSION}" \
 && curl -fsSL "$base/manifest.json" -o "$d/manifest.json" \
 && curl -fsSL "$base/manifest.json.sig" -o "$d/manifest.json.sig" \
 && export GNUPGHOME="$d/gnupg" && mkdir -m700 "$GNUPGHOME" \
 && curl -fsSL https://downloads.claude.ai/keys/claude-code.asc | gpg -q --import \
 && gpg -q --status-fd 1 --verify "$d/manifest.json.sig" "$d/manifest.json" > "$d/gpg-status" \
 && awk -v k="$fpr" '$2 == "VALIDSIG" && $NF == k { ok = 1 } END { exit !ok }' "$d/gpg-status" \
 && sum=$(jq -r --arg p "$p" '.platforms[$p].checksum // empty' "$d/manifest.json") \
 && curl -fsSL "$base/$p/claude" -o "$d/claude" \
 && echo "${sum:?no checksum for $p}  $d/claude" | sha256sum -c - \
 && install -m0755 "$d/claude" /usr/local/bin/claude \
 && rm -rf "$d"

# OpenCode releases publish no checksum file.
# Must stay on 2.x (smoke.sh checks it); Renovate offers the highest version, and the anchored extractVersion
# skips the repository's process-daemon-v* releases.
# renovate: datasource=github-releases depName=anomalyco/opencode extractVersion=^v(?<version>.+)$
ARG OPENCODE_VERSION=2.5.1
RUN case "$(uname -m)" in x86_64) p=linux-x64 ;; aarch64) p=linux-arm64 ;; esac; d=$(mktemp -d) \
 && curl -fsSL "https://github.com/anomalyco/opencode/releases/download/v${OPENCODE_VERSION}/opencode-$p.tar.gz" -o "$d/opencode.tgz" \
 && tar -xzf "$d/opencode.tgz" -C "$d" \
 && install -m0755 "$d/opencode" /usr/local/bin/opencode \
 && rm -rf "$d"

# No self-updating, system-wide, for both agents; a version changes only through a tested pull request.
# - Claude Code: the managed settings file applies to every user, cannot be overridden by a user's own
#   settings, and survives a scrubbed environment. DISABLE_UPDATES also blocks `claude update`.
# - OpenCode 2 reads only the environment and the user's own config for its update check (its system config,
#   /etc/opencode, does not reach the updater), so the variable is set for every way in: the image's ENV
#   (CI jobs, docker run/exec), /etc/environment (PAM logins: su -l, ssh) and environment.d (services under a
#   systemd user manager).
ENV DISABLE_AUTOUPDATER=1 DISABLE_UPDATES=1 OPENCODE_DISABLE_AUTOUPDATE=1
RUN install -d /etc/claude-code /etc/environment.d \
 && printf '{\n  "env": {\n    "DISABLE_AUTOUPDATER": "1",\n    "DISABLE_UPDATES": "1"\n  }\n}\n' \
      > /etc/claude-code/managed-settings.json \
 && printf '%s\n' DISABLE_AUTOUPDATER=1 DISABLE_UPDATES=1 OPENCODE_DISABLE_AUTOUPDATE=1 \
      | tee -a /etc/environment > /etc/environment.d/50-no-self-update.conf

# Docker's apt repository keeps old versions, so these pin. containerd.io pins its package revision too, since
# Docker republishes it under new revisions. The packages enable docker.service and containerd.service for systemd,
# which the core systemd image relies on; here, without systemd, start-docker runs the engine on demand.
# renovate: datasource=deb depName=docker-ce extractVersion=^5:(?<version>[^-]+)-
ARG DOCKER_VERSION=29.10.2
# renovate: datasource=deb depName=docker-buildx-plugin extractVersion=^(?<version>[^-]+)-
ARG BUILDX_VERSION=0.39.1
# renovate: datasource=deb depName=docker-compose-plugin extractVersion=^(?<version>[^-]+)-
ARG COMPOSE_VERSION=5.8.1
# renovate: datasource=deb depName=containerd.io versioning=deb extractVersion=^(?<version>[^~]+)~
ARG CONTAINERD_VERSION=2.4.3-1
RUN install -m0755 -d /etc/apt/keyrings \
 && curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc \
 && . /etc/os-release \
 && echo "deb [signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
      > /etc/apt/sources.list.d/docker.list \
 && apt-get update --error-on=any \
 && apt-get install -y --no-install-recommends \
      "docker-ce=5:${DOCKER_VERSION}-*" "docker-ce-cli=5:${DOCKER_VERSION}-*" \
      "docker-buildx-plugin=${BUILDX_VERSION}-*" "docker-compose-plugin=${COMPOSE_VERSION}-*" "containerd.io=${CONTAINERD_VERSION}~*" \
 && rm -rf /var/lib/apt/lists/* \
 && usermod -aG docker dev
COPY --chmod=0755 start-docker /usr/local/bin/start-docker
