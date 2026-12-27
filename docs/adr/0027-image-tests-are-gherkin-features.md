# Image tests are Gherkin features

An image's promises are written as Gherkin features, in the glossary's words, and checked against the built image. A
feature says what a user of the image can count on; how that is checked stays out of it, so the features can be
read, and reviewed, as the list of what each image promises.

That holds only while the text is what is checked, so a promise's facts belong to the feature. Its values are read
from the text by the check. Its preconditions are stated, and checked to hold. Its title claims no more than its
steps check.

A scenario is written to pass on its own and in any order; no run shuffles them, so that is for review to see to.
Scenarios that only observe may share a running container, because
starting systemd is slow; a scenario that changes what another could see gets its own. One run of an image's
tests then reports every broken promise of that image, not only the first.

Template tests follow the same rules for the Coder template's promises. They need a real Coder deployment, so people run
them before merging a change, and CI does not.

## Considered Options

- Shell scripts, one per image: nothing to install, but the promises were buried in the commands, each check
  depended on what the ones before it left behind, and the first failure hid the rest.
- Plain pytest: one layer less, but the promises would be readable only through code.
- Features written as commands and expected output: few steps to maintain, but they are shell scripts in another
  syntax, and say nothing about why a check matters.
- A new container for every scenario: the simplest rule, but most of the run would be spent starting systemd.

## Consequences

- Running the image tests takes development packages, which the images themselves never carry.
- Testing an image takes longer than the shell scripts did, since each changing scenario starts a system of its own.
- Tests of the repository's own scripts are not promises to anyone, and stay plain pytest.
