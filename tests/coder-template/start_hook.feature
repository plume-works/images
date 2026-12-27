Feature: The start hook in a workspace
  A trusted repository prepares the workspace for itself, before the agent services start in it.

  Scenario: The start hook runs before the agent services start
    Given a workspace whose repository asks for jq 1.7.1 and has a start hook that notes what it finds
    And its template chose to pre-approve remote control and to trust the workspace
    Then the start hook ran as dev in the repository
    And the start hook found jq 1.7.1
    And the start hook found the Coder agent's environment
    And the start hook found the agent services not started
    And the startup script succeeded
    And the agent services are started

  Scenario: The start hook fails
    Given a workspace whose repository has a start hook that fails
    And its template chose to pre-approve remote control and to trust the workspace
    Then the startup script failed, saying "/home/dev/repo's start hook failed"
    And the agent services are started

  Scenario: The start hook does not run without the repository's tools
    Given a workspace whose repository has a start hook, and asks for jq no-such-version, which does not exist
    And its template chose to pre-approve remote control and to trust the workspace
    Then the startup script failed, saying "could not install the tools /home/dev/repo's mise.toml lists"
    And the startup script did not say "start hook failed"
    And the start hook has not run

  Scenario: An untrusted repository's start hook does not run
    Given a workspace whose template switched off trust, and whose repository has a start hook
    Then the startup script succeeded
    And the start hook has not run
