Feature: Opening a repository in the devcontainer base image
  A repository names the image in the usage doc's privileged-mode snippet, and the image brings the rest.

  Scenario: What the image asks of an editor
    Given the image has been built
    Then its devcontainer metadata is exactly
      """
      [{
        "remoteUser": "dev",
        "overrideCommand": false,
        "onCreateCommand": "mise install",
        "postStartCommand": "mise install && if mise tasks info pluwe-image-on-start >/dev/null 2>&1; then mise run pluwe-image-on-start; fi",
        "customizations": {"vscode": {"extensions": ["anthropic.claude-code"]}}
      }]
      """

  Scenario: An editor is told to install the Claude Code extension
    Given a repository that uses the usage doc's snippet
    Then its merged configuration lists the extension anthropic.claude-code

  Scenario: The dev container runs the image's own system
    Given a repository opened in a dev container
    Then systemd is the main process

  Scenario: The user is dev
    Given a repository opened in a dev container
    Then commands run as dev

  Scenario: The repository's tools are installed when it is first opened
    Given a repository opened in a dev container
    And its mise.toml asks for jq 1.7.1
    Then it gets jq 1.7.1

  Scenario: Claude Code is told to fetch plugins over HTTPS
    Given a repository opened in a dev container
    Then CLAUDE_CODE_PLUGIN_PREFER_HTTPS is set to 1

  Scenario: Docker works inside
    Given a repository opened in a dev container
    Then the dev container runs a container to completion
