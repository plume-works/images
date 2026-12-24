Feature: Stopping and starting the container
  Stopping the container shuts the system down in order, and its Docker engine picks up where it left off.

  Scenario: Stopping the container shuts systemd down
    Given a freshly booted system
    And its engine runs a container that ignores requests to stop
    When the container is stopped
    Then systemd has shut down by itself

  Scenario: Containers outlive the time the system is down
    Given a freshly booted system
    And its engine runs a container that ignores requests to stop
    When the container is stopped, and started again 30 seconds later
    Then the engine is back
    And the Docker cleanup with every age set to "20s" keeps the container, not counting the time the system was down
    And the engine's container was stopped with the system and starts again
