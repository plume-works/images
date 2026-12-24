Feature: Changing a dev container
  A repository keeps evolving, and its dev container follows without losing what the user keeps at home.

  Scenario: Changed tools are installed at the next start
    Given a repository that uses the usage doc's snippet
    And it was opened, its tools changed and its dev container stopped
    When it is opened again
    Then its dev container is the same one, with the changed tools

  Scenario: Home survives a rebuild
    Given a repository that uses the usage doc's snippet
    And it was opened and a file written to the user's home
    When its dev container is rebuilt
    Then the file is still there

  Scenario: A devcontainer Feature can be added
    The Feature has no entrypoint of its own: Features that start daemons clash with systemd.

    Given a repository that uses the usage doc's snippet
    And it adds a devcontainer Feature
    When it is opened
    Then systemd is the main process
    And the Feature is applied
