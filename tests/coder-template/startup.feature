Feature: A startup that goes wrong
  A repository that cannot be prepared makes the startup script fail, but never keeps the agent services from starting.
  They do not start without the Coder agent's environment.

  Scenario: The repository cannot be cloned
    Given a workspace whose template asks for the branch no-such-branch, which its repository lacks
    Then the startup script failed, saying "at branch no-such-branch into /home/dev/repo"
    And the agent services are started

  Scenario: The agent services pick up a repository cloned later
    Given a workspace whose template asks for the branch no-such-branch, which its repository lacks
    And its repository is not cloned
    And nobody has signed in to Claude
    And remote control has not got as far as asking for a sign-in
    When the user clones it from a terminal
    Then OpenCode's server answers
    And remote control asks for a sign-in

  Scenario: The repository's tools cannot be installed
    Given a workspace whose repository asks for jq no-such-version, which does not exist
    And its template chose to pre-approve remote control and to trust the workspace
    Then the startup script failed, saying "could not install the tools /home/dev/repo's mise.toml lists"
    And the agent services are started
    And OpenCode's server answers

  Scenario: The environment cannot be handed over
    Given a workspace whose Coder agent has a variable systemd does not accept
    Then the startup script failed, saying "could not hand the environment to dev's systemd"
    And the agent services are not started
