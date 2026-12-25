Feature: Cleaning up the Docker engine
  A long-running system removes what its engine no longer uses once it is old enough, and nothing else.

  Scenario: What was just made stays
    Given a freshly booted system
    And its engine holds unused things of every kind, and a running container
    When the Docker cleanup runs as shipped
    Then every unused thing is still there

  Scenario: The ages it ships with
    Given a freshly booted system
    Then the Docker cleanup's ages are
      | kind              | age  |
      | stopped container | 168h |
      | anonymous volume  | 168h |
      | named volume      | off  |
      | image             | 168h |
      | build cache       | 168h |

  Scenario: A kind that is switched off stays
    Given a freshly booted system
    And its engine holds unused things of every kind, and a running container
    When the Docker cleanup runs 2 seconds later with every age set to "off"
    Then every unused thing is still there

  Scenario: What is older than its age goes
    Given a freshly booted system
    And its engine holds unused things of every kind, and a running container
    When the Docker cleanup runs 3 seconds later with every age set to "1s"
    Then every unused thing is gone
    And the running container and its image are untouched

  Scenario: One kind's failure does not stop the others
    Given a freshly booted system
    And its engine holds unused things of every kind, and a running container
    And removing a container fails
    When the Docker cleanup runs 3 seconds later with every age set to "1s"
    Then the cleanup reports failure
    And the stopped container is still there
    And the unused named volume, image and build cache are gone

  Scenario: An age Docker does not understand is refused
    Given a freshly booted system
    When the Docker cleanup runs 0 seconds later with every age set to "7d"
    Then the cleanup reports failure
