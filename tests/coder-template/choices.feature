Feature: The Coder template's choices for Claude Code
  A template can switch its choices off, and a repository's mistakes stay contained.

  Scenario: Everything optional is switched off
    Given a workspace whose template switched off Claude pre-approval and the repository's plugins
    And its repository enables one plugin and leaves another off
    Then only Claude's onboarding is granted
    And no plugin is installed
    And the user's Claude settings are exactly the Claude default settings

  Scenario: An untrusted repository's tools are left for the user to install
    Given a workspace whose template switched off trust, and whose repository asks for jq 1.7.1
    And the startup script succeeded
    And jq 1.7.1 is not installed
    When the user runs mise install in the repository
    Then jq 1.7.1 is installed

  Scenario: Claude is set up again whenever the agent services start
    Given a workspace whose template switched off Claude pre-approval and the repository's plugins
    When the agent services are stopped, the user's Claude files deleted, and the agent services started again
    Then only Claude's onboarding is granted
    And the user's Claude settings are exactly the Claude default settings

  Scenario: A repository's broken plugins leave the rest of Claude's setup working
    Given a workspace whose repository also enables a missing plugin and declares a malformed marketplace
    And its template chose to pre-approve remote control and to trust the workspace
    And its template chose to install the repository's plugins
    Then the plugin install fails, naming both
    And the repository's other plugin is installed
    And Claude's other setup steps have run
    And remote control has not failed

  Scenario: A repository's empty plugin setting counts as none
    Given a workspace whose repository leaves its enabled plugins null
    And its template chose to install the repository's plugins
    Then the plugin install succeeds
    And no plugin is installed
