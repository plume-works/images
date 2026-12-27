Feature: Changing a dev container
  A repository keeps evolving, and its dev container follows without losing what the user keeps at home.

  Scenario: Changed tools are installed at the next start
    Given a repository that uses the usage doc's snippet
    And it was opened asking for jq 1.7.1, then its dev container was stopped
    When its mise.toml asks for jq 1.8.0 instead and it is opened again
    Then it has the same dev container
    And it gets jq 1.8.0

  Scenario: The start hook runs at every start
    Given a repository that uses the usage doc's snippet
    And its start hook counts its runs
    When it is opened, its dev container stopped, and it is opened again
    Then its start hook has run 2 times

  Scenario: A failing start hook is reported
    Given a repository that uses the usage doc's snippet
    And its start hook fails
    Then opening it fails

  Scenario: Home survives a rebuild
    Given a repository that uses the usage doc's snippet
    And it was opened and a file written to the user's home
    When its dev container is rebuilt
    Then the file is still there

  Scenario: A devcontainer Feature can be added
    The Feature has no entrypoint of its own: Features that start daemons clash with systemd.

    Given a repository that uses the usage doc's snippet
    And it adds the devcontainer Feature ghcr.io/devcontainers/features/github-cli:1
    When it is opened
    Then systemd is the main process
    And the devcontainer Feature ghcr.io/devcontainers/features/github-cli:1 is applied
