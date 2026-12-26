Feature: Keeping the main checkout up to date
  The cloned repository follows its remote, without ever disturbing what the user has in it.

  Scenario: The main checkout is pulled every 10 minutes
    Given a workspace of its own handed over to its agent services
    Then the main checkout's pull has succeeded
    And a timer is due to pull the main checkout 10 minutes after its last pull

  Scenario: New commits reach the main checkout
    Given a workspace of its own handed over to its agent services
    And the repository's remote has a commit the main checkout lacks
    When the main checkout is pulled
    Then the main checkout is at the remote's commit

  Scenario: The user's own work is left alone
    Given a workspace of its own handed over to its agent services
    And the repository's remote has a commit the main checkout lacks
    And the user has a commit and an uncommitted change of their own in the main checkout
    When the main checkout is pulled
    Then the pull fails, saying "Not possible to fast-forward"
    And the user's commit and uncommitted change are still there
    And the agent services are still started
