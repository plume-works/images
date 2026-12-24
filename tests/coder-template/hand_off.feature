Feature: Handing a workspace over to its agent services
  The Coder agent prepares the cloned repository, then starts the agent services with everything already in place.

  Scenario: The Coder agent runs as the workspace user
    Given a workspace handed over to its agent services
    Then the Coder agent ran as dev, with the token its template uploaded
    And the Coder agent looks for tools among mise's first
    And the agent services are started

  Scenario: Agent services use the repository's tools
    Given a workspace handed over to its agent services
    Then an agent service in the repository gets the repository's tools

  Scenario: Claude pre-approval grants everything the template chose
    Given a workspace handed over to its agent services
    Then Claude's onboarding is completed
    And remote control's consent is granted
    And the repository is trusted
    And project MCP servers are approved for the whole workspace, not just for the repository

  Scenario: Claude's files may live in a dotfiles checkout
    Given a workspace handed over to its agent services
    Then Claude's two settings files are still links into the dotfiles checkout
    And the checkout's file keeps the user's own key beside the approvals
    And the Claude default settings are written to the checkout, though it had no such file

  Scenario: The repository's plugins are installed
    Given a workspace handed over to its agent services
    Then the plugin the repository enables is installed, and the one it leaves off is not
    And the plugin install succeeded

  Scenario: Restarting the workspace installs the plugins again
    Given a workspace of its own handed over to its agent services
    When the steps that set Claude up run again
    Then the plugin the repository enables is installed, and the one it leaves off is not

  Scenario: The repository's plugins stay updated
    Given a workspace of its own handed over to its agent services
    And another run of the plugin install is scheduled
    When the repository's plugin has a new version and the scheduled run comes
    Then the new version is installed
