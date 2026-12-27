# Images

Container images published by plume-works for running and developing software with coding agents.

## Language

**Core image**:
An image holding only what the images themselves need, a Docker engine, mise and the Claude Code and OpenCode command-line tools, used directly by CI jobs and as the root every other image here is built on. A repository's toolchains come from its mise.toml.
_Avoid_: Tools image, base image, CI image

**mise.toml**:
The file in which a repository lists the tools its work needs, which mise installs wherever the repository is checked out.
_Avoid_: Tool manifest, `.tool-versions`, a mise configuration

**Core systemd image**:
The core image with systemd as its main process and the Docker engine run as a service, the shared parent of the Coder template image and the devcontainer base image.
_Avoid_: Systemd base, init image

**Coder template image**:
The image a Coder template runs directly as its workspace container, adding to the core systemd image what a long-running workspace needs.
_Avoid_: Workspace image, deploy image

**Coder template**:
The Coder workspace definition that runs the Coder template image, kept in this repository with the image it is coupled to.
_Avoid_: Workspace template

**Devcontainer base image**:
The image a repository's `devcontainer.json` names for a dev container opened from local VS Code, adding to the core systemd image what an attached editor needs.
_Avoid_: Devcontainer image, devcontainer runtime

**Agent service**:
A long-running app (such as OpenCode's server or Claude remote control) that the Coder template image runs for the workspace user once the Coder agent has handed over its environment.
_Avoid_: User service, background agent

**Workspace trust**:
The Coder template's choice to treat the workspace as the sandbox and trust its cloned repository: Claude Code trusts it, mise installs the tools its mise.toml lists, and its start hook runs.
_Avoid_: Claude trust, trusted checkout

**Start hook**:
The one task a repository may define to prepare a workspace or dev container for its own work, run in the checkout at every start once the repository's tools are installed; in a workspace, only under workspace trust. CI jobs and plain containers never run it.
_Avoid_: Setup script, init hook, lifecycle hook

**Claude pre-approval**:
Answering Claude Code's first-run questions for the workspace user before Claude Code asks them: its onboarding.
_Avoid_: Seeding, auto-trust

**Claude default settings**:
The Claude Code user settings the Coder template image gives every workspace user, taking precedence over the user's own.
_Avoid_: Managed settings, baked-in settings

**Image test**:
A check that a built image keeps a promise made to its users.
_Avoid_: Smoke test

**Template test**:
A check, on a real Coder deployment, that a workspace of the Coder template keeps a promise made to its users.
_Avoid_: Rollout check, end-to-end test
