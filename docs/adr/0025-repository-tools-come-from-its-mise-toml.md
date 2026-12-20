# A repository's tools come from its mise.toml

The core image carries only what the images themselves need to run, plus a few interactive conveniences.
Every other tool a repository's work needs is the repository's own, listed in its mise.toml, so a repository
chooses and pins its tools without waiting for a new image, and the image does not grow with every
repository's needs.

Wherever a repository is checked out — a workspace, a dev container or a CI job — its tools are installed from
its mise.toml and take precedence over the image's own, for every user except root. In a workspace, installing
is part of workspace trust. The installed tools persist with the home directory; the image's own tools never
go there, since a home is filled from the image only once and would freeze them.

## Considered Options

- An admission rule: a toolchain joins the core image once two repositories need it in CI, and mise is only
  for what the rule keeps out. The image grew with every repository's needs, and a tool moved only with a new
  image.
- Keeping mise's tools and every user tool directory off `PATH`. Every user, service and CI step would have to
  turn mise on before it could use a repository's tools.
- Bun in the image as the default for every Node and npm tool, with Node left out until something needed it. Which
  runtime a repository's JavaScript tools use is the repository's choice.
- Installing the image's own tools through mise too. A repository's mise.toml would then change what the image
  itself runs.
- Keeping mise's tools outside the home. Every rebuild would reinstall them from scratch.

## Consequences

- A CI job that needs its repository's tools installs them in a step of its own.
- Images built on these ones install for themselves the tools the core image no longer carries.
