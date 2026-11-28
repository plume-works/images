# Template deployed from main

CI pushes the Coder template to the maintainer's Coder servers, one amd64 and one arm64, whenever it changes on
`main`. The servers are reachable only on the maintainer's home network, so CI joins the maintainer's tailnet for
the run, with a short-lived identity granted to this repository rather than a stored key. Each server gets its own
credential, usable only from `main`.

## Considered Options

- Pushing by hand after each merge: the servers drift behind `main`, and Renovate's digest bumps reach no one
  until someone remembers.
- A poller on the home network that pulls `main` and pushes: nothing exposed to CI, but failures are visible only
  on the home network, not beside the commit that caused them.
- A self-hosted GitHub runner on the home network: a standing foothold on that network for a public repository.

## Consequences

- Every change merged to the template is live on both servers within minutes. A person's change is gated by the
  manual check before merging; Renovate's self-merged digest bumps go live gated by CI alone.
- A failed push shows as a failed run on `main` and leaves that server on its previous version.
- The deployment depends on the tailnet and on credentials kept outside the repository, which expire and must be
  renewed.
