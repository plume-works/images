# One start hook per repository

Repositories need different preparation, and until now only a dev container could run any. A repository now
defines one start hook, a mise task with an agreed name, and a workspace and a dev container both run it at every
start, after the repository's tools are installed. It must therefore be safe to repeat, and quick when there is
nothing left to do.

It runs as the workspace user, who can use sudo. In a workspace it is part of workspace trust, since it runs the
repository's code with the user's Coder secrets, and the agent services wait for it. If it fails, each environment
does what it does when installing the tools fails.

## Considered Options

- Separate hooks for creation and for each start. A workspace's container is new at every start and a dev
  container's is not, so "creation" would mean something different in each.
- A script at an agreed path. It would be a convention of our own beside the one mise already gives.
- mise's own hook after installing tools. It would also run in CI and at every background update of a workspace, and
  its failure is only a warning.
- Running the dev container's lifecycle commands in a workspace. We would have to reimplement part of the dev
  container specification.
- Running the hook again when a background update changes the checkout. It could disturb work in progress.

## Consequences

- What the hook installs outside home is lost at every workspace start and installed again.
- A changed hook takes effect at the next start, or when run by hand.
- A hook that never ends keeps a workspace's agent services from starting.
