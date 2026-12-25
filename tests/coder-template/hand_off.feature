Feature: Handing a workspace over to its agent services
  The Coder agent prepares the cloned repository, then starts the agent services with everything already in place.

  Scenario: The Coder agent runs as the workspace user
    Given a workspace handed over to its agent services
    Then the Coder agent ran as dev, with the token its template uploaded
    And the Coder agent looks for tools among mise's first
    And the startup script succeeded
    And the agent services are started

  Scenario: Files where the startup script starts are not run in place of Python's own modules
    Given a workspace handed over to its agent services
    And its startup script started in a directory with a file named like the Python module subprocess, which leaves a mark
    Then that file left no mark
    And the startup script succeeded

  Scenario: Services use the repository's tools
    Given a workspace handed over to its agent services
    And its repository asks for jq 1.7.1 in its mise.toml
    Then a service of the workspace user's in the repository gets jq 1.7.1

  Scenario: Claude pre-approval grants everything the template chose
    Given a workspace handed over to its agent services
    And its template chose to pre-approve remote control and to trust the workspace
    Then Claude's onboarding is completed
    And remote control's consent is granted
    And the repository is trusted
    And project MCP servers are approved for the whole workspace, not just for the repository

  Scenario: Claude's files may live in a dotfiles checkout
    Given a workspace handed over to its agent services
    And its template chose to pre-approve remote control and to trust the workspace
    And its repository enables one plugin and leaves another off
    And its template chose to install the repository's plugins
    And the user's Claude files were links into a dotfiles checkout, which had no Claude settings yet
    Then the user's Claude files are still those links
    And the checkout's file keeps the user's own key beside the approvals
    And the Claude default settings are written to the checkout

  Scenario: The repository's plugins are installed
    Given a workspace handed over to its agent services
    And its template chose to install the repository's plugins
    And its repository enables one plugin and leaves another off
    Then the plugin the repository enables is installed, and the one it leaves off is not
    And the plugin install succeeded

  Scenario: Setting Claude up again keeps the repository's plugins
    Given a workspace of its own handed over to its agent services
    And its repository enables one plugin and leaves another off
    And version 1.0.0 of the repository's plugin is installed
    When the steps that set Claude up run again
    Then the plugin the repository enables is installed, and the one it leaves off is not

  Scenario: Installing the repository's plugins again updates them
    Given a workspace of its own handed over to its agent services
    And a timer is due to run the plugin install again
    And version 1.0.0 of the repository's plugin is installed
    When the repository's plugin moves to version 1.0.1 and the plugin install runs again
    Then version 1.0.1 of the repository's plugin is installed
