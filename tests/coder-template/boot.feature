Feature: The Coder template image without its template
  Run as a plain container, with none of the files the Coder template uploads, the image waits for a Coder agent.

  Background:
    Given a container that Coder uploaded nothing to

  Scenario: The system boots cleanly
    Then it is running with no failed units

  Scenario: The Coder agent waits for its template
    Then the Coder agent is enabled but not running

  Scenario: Agent services wait for the Coder agent
    Then no agent service is running
