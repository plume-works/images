Feature: A running core systemd image
  systemd runs the container, and everything it runs is ready without anyone logging in.

  Background:
    Given a system that has finished booting

  Scenario: The system boots cleanly
    Then it is running with no failed units

  Scenario: systemd runs the container
    Then systemd is the main process
    And the default user is root

  Scenario: The journal covers services but not the host's kernel
    Then the journal holds entries, those of the Docker service included
    And the journal holds nothing from the kernel log

  Scenario: The Docker engine is a service
    Then the Docker service is active
    And the engine runs a container to completion

  Scenario: Dev's service manager needs no login
    Given nobody has logged in
    Then dev's systemd user manager is running

  Scenario: Dev's services look for mise's tools first
    Then dev's user services look for tools among mise's first

  Scenario: The SSH client
    Then dev can start an SSH agent and query it

  Scenario: No operating system update is scheduled
    Then no operating system update is scheduled or running

  Scenario: The Docker cleanup is scheduled
    Then the Docker cleanup runs daily
