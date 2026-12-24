Feature: Opening a repository in the devcontainer base image
  A repository names the image in the usage doc's privileged-mode snippet, and the image brings the rest.

  Scenario: What the image asks of an editor
    Given the image has been built
    Then its metadata asks for exactly the remote user, the Claude Code extension, its own entrypoint and the repository's tools

  Scenario: The editor installs the Claude Code extension
    Given a repository that uses the usage doc's snippet
    Then its merged configuration installs the Claude Code extension

  Scenario: The dev container runs the image's own system
    Given a repository opened in a dev container
    Then systemd is the main process

  Scenario: The user is dev
    Given a repository opened in a dev container
    Then commands run as dev

  Scenario: The repository's tools are installed when it is first opened
    Given a repository opened in a dev container
    Then its own tools take precedence over the image's

  Scenario: Claude's plugins install without SSH keys
    Given a repository opened in a dev container
    Then Claude Code prefers HTTPS for plugins

  Scenario: Docker works inside
    Given a repository opened in a dev container
    Then the dev container runs a container to completion
