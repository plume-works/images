Feature: Running the agent services
  Each agent service keeps its app running where the user can watch it, reachable from the workspace only.

  Scenario: Each app can be watched in its own tmux
    Given a workspace handed over to its agent services
    Then OpenCode's server runs in the tmux named after its service
    And remote control runs in the tmux named after its service

  Scenario: Secrets reach the agent services
    Given a workspace handed over to its agent services
    Then OpenCode's server has the variable the Coder agent handed over

  Scenario: OpenCode's password guards its API
    Given a workspace handed over to its agent services
    Then OpenCode's API answers with the password handed over
    And OpenCode's API refuses a request without it
    And OpenCode's web page answers without it, for Coder's health check

  Scenario: Nothing is reachable from outside the workspace
    Given a workspace handed over to its agent services
    When OpenCode's server is up
    Then everything that listens does so on localhost only

  Scenario: A user's own window does not disturb OpenCode
    Given a workspace of its own handed over to its agent services
    When a user opens a window beside OpenCode's, and it ends
    Then the same OpenCode server is still running

  Scenario: A killed OpenCode server comes back
    Given a workspace of its own handed over to its agent services
    When OpenCode's server is killed
    Then a new OpenCode server answers with the password handed over
    And the agent services are still started

  Scenario: Remote control waits for a sign-in
    Given a workspace handed over to its agent services
    When remote control has been restarted twice for want of a sign-in
    Then it has not given up
    And it never saw the long-lived token that would stop it
    And the agent services are still started

  Scenario: Remote control sessions drop the cloud prompt
    Given a workspace of its own handed over to its agent services
    When a remote control session starts with a cloud prompt
    Then the session's prompt is emptied and its other files are left alone

  Scenario: The journal gets an app's last screen
    Given a workspace of its own handed over to its agent services
    When an app that redraws its screen ends with an error under an agent service
    Then the service reports the app's exit status
    And the service's journal holds exactly the app's last screen
    And the app's tmux is gone

  Scenario: Stopping an agent service ends its tmux
    Given a workspace of its own handed over to its agent services
    When the agent services are stopped
    Then no agent service's tmux is left
