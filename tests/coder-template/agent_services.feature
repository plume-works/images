Feature: Running the agent services
  Each agent service keeps its app running where the user can watch it, reachable from the workspace only.

  Scenario: OpenCode's server can be watched in its tmux
    Given a workspace handed over to its agent services
    Then OpenCode's server runs in the tmux named after its service

  Scenario: A user's secrets reach OpenCode's server
    Given a workspace handed over to its agent services
    And its user defined the secret IMAGE_TEST_VAR
    And OpenCode's server is up
    Then OpenCode's server has the secret IMAGE_TEST_VAR

  Scenario: OpenCode's password guards its API
    Given a workspace handed over to its agent services
    And its user defined the secret OPENCODE_PASSWORD
    And OpenCode's server is up
    Then OpenCode's API answers with that password
    And OpenCode's API refuses a request without it
    And OpenCode's web page answers without it, for Coder's health check

  Scenario: Agent services listen on localhost only
    Given a workspace handed over to its agent services
    And OpenCode's server is up
    Then everything that listens does so on localhost only

  Scenario: A user's own window does not disturb OpenCode
    Given a workspace of its own handed over to its agent services
    And OpenCode's server is up
    When a user opens a window beside OpenCode's, and it ends
    Then the same OpenCode server is still running

  Scenario: A killed OpenCode server comes back
    Given a workspace of its own handed over to its agent services
    And its user defined the secret OPENCODE_PASSWORD
    And OpenCode's server is up
    When OpenCode's server is killed
    Then a new OpenCode server answers with the user's password
    And the agent services are still started

  Scenario: Remote control waits for a sign-in
    Given a workspace handed over to its agent services
    And nobody has signed in to Claude
    When remote control has been restarted 2 times
    Then the journal shows it asking for a sign-in
    And it has not given up
    And the agent services are still started

  Scenario: A long-lived token does not reach remote control
    It would stop remote control, though the user may well define it for terminal use.

    Given a workspace handed over to its agent services
    And nobody has signed in to Claude
    And its user defined the secret CLAUDE_CODE_OAUTH_TOKEN
    And remote control refuses to start with that token
    When remote control has been restarted 2 times
    Then the journal shows it asking for a sign-in
    And the journal does not show it refusing the token

  Scenario: A remote control session's cloud prompt is emptied
    Given a workspace of its own handed over to its agent services
    And the prompt scrubber is running
    When a remote control session starts with a cloud prompt
    Then the session's prompt is emptied and its other files are left alone

  Scenario: The journal gets an app's last screen
    Given a workspace of its own handed over to its agent services
    When an app that redraws its screen ends with exit status 3 under run-in-tmux
    Then its service reports exit status 3
    And its service's journal holds exactly the app's last screen
    And the app's tmux is gone

  Scenario: Stopping the agent services ends remote control's tmux
    Given a workspace of its own handed over to its agent services
    And remote control stays up, as it does after a sign-in
    When the agent services are stopped
    Then remote control's tmux is gone

  Scenario: Stopping the agent services ends OpenCode's tmux
    Given a workspace of its own handed over to its agent services
    And OpenCode's tmux is up
    When the agent services are stopped
    Then OpenCode's tmux is gone
