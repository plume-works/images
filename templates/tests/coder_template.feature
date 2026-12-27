Feature: The Coder template on a real Coder deployment
  What a workspace gives its users only where there is Coder and sysbox, on the version of the template in this
  checkout.

  Scenario: The workspace comes back from an update of the template
    Given a workspace updated to this checkout's template from the live version
    Then the startup script succeeded
    And the agent services are started
    And remote control is running, or waiting to be tried again

  Scenario: The repository is updated when the workspace starts
    Given a workspace updated to this checkout's template from the live version
    Then the repository's update has succeeded

  Scenario: VS Code in the browser is available
    Given a workspace updated to this checkout's template from the live version
    Then code-server answers

  Scenario: Home survives an update of the template, and Docker images do not
    Given a workspace updated to this checkout's template from the live version
    And before the update, it had a file in home and a Docker image
    Then the file is still there
    And the Docker image is gone

  Scenario: The workspace runs under sysbox
    Given a workspace updated to this checkout's template from the live version
    Then its container's runtime is sysbox

  Scenario: Coder secrets reach OpenCode's server
    Given a workspace updated to this checkout's template from the live version
    And its user has defined Coder secrets
    And OpenCode's server answers
    Then OpenCode's server has every one of them

  Scenario: Commits carry the name and email of the Coder account
    Given a workspace updated to this checkout's template from the live version
    Then a commit made in the repository has the Coder account's name and email

  Scenario: Git needs no sign-in beyond the user's token
    Given a workspace updated to this checkout's template from the live version
    And its repository is on GitHub
    And its user has a GitHub token among their Coder secrets, and has not signed in to GitHub otherwise
    Then a branch can be pushed to the repository, and deleted again

  Scenario: A killed OpenCode server comes back
    Given a workspace of its own on this checkout's template
    And OpenCode's server answers
    When OpenCode's server is killed
    Then a new OpenCode server answers

  Scenario: Stopping a workspace leaves its container time to shut down
    Given a workspace of its own on this checkout's template
    And it runs a system service that takes 5 seconds to shut down
    When the workspace is stopped, and started again
    Then the service had shut down completely
    And the stop took less than 60 seconds, after which Docker would have killed the container
