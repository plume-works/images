Feature: Keeping the repository up to date
  The main checkout follows its remote, and the repository's tools and plugins follow the checkout, without ever
  disturbing what the user has in it.

  Scenario: The repository is updated every 10 minutes
    Given a workspace handed over to its agent services
    Then the repository's update has succeeded
    And a timer is due to update the repository 10 minutes after its last update

  Scenario: An update brings new commits, with the tools and plugins they ask for
    Given a workspace of its own handed over to its agent services
    And its template chose to pre-approve remote control and to trust the workspace
    And its template chose to install the repository's plugins
    And jq 1.7.1 is not installed
    And version 1.0.0 of the repository's plugin is installed
    And the repository's remote has a commit that asks for jq 1.7.1 and moves the plugin to version 1.0.1
    When the repository is updated
    Then the repository's update has succeeded
    And the main checkout is at the remote's commit
    And jq 1.7.1 is installed
    And version 1.0.1 of the repository's plugin is installed

  Scenario: The user's own work is left alone
    Given a workspace of its own handed over to its agent services
    And its template chose to install the repository's plugins
    And version 1.0.0 of the repository's plugin is installed
    And the repository's remote has a commit the main checkout lacks
    And the user has a commit of their own and an uncommitted move of the plugin to version 1.0.1
    When the repository is updated
    Then the update fails, saying "could not fast-forward the main checkout"
    And the main checkout's commit and uncommitted change are as they were
    And version 1.0.1 of the repository's plugin is installed
    And the agent services are still started

  Scenario: An uncommitted change is left alone, even where the user's git would stash it
    Given a workspace of its own handed over to its agent services
    And the user's git stashes uncommitted changes around a merge
    And the repository's remote has a commit that moves the plugin to version 1.0.1
    And the user has an uncommitted move of the plugin to version 1.0.2
    When the repository is updated
    Then the update fails, saying "could not fast-forward the main checkout"
    And the main checkout's commit and uncommitted change are as they were

  Scenario: A file the user's git ignores is not overwritten
    Given a workspace of its own handed over to its agent services
    And the user has a file .env in the main checkout, which their git ignores
    And the repository's remote has a commit that adds a file .env
    When the repository is updated
    Then the update fails, saying "could not fast-forward the main checkout"
    And the user's file .env is as it was

  Scenario: A push with a lease does not drop a commit only the update has fetched
    Given a workspace of its own handed over to its agent services
    And the user has amended a commit they had pushed to the branch feature
    And someone else has pushed a commit to the branch feature
    And the repository is updated, which fetches that commit
    When the user pushes the branch feature with a bare force-with-lease
    Then the push is rejected
    And the remote's branch feature still has the other commit

  Scenario: A commit the user took back stays taken back
    Given a workspace of its own handed over to its agent services
    And the repository's remote has a commit that moves the plugin to version 1.0.1
    And the repository is updated, and the user takes that commit back with a soft reset
    And the repository's remote has a commit the main checkout lacks
    When the repository is updated
    Then the update fails, saying "could not fast-forward the main checkout"
    And the main checkout's commit and uncommitted change are as they were

  Scenario: Pulling by hand after a reset lets updates follow the remote again
    Given a workspace of its own handed over to its agent services
    And the repository's remote has a commit the main checkout lacks
    And the repository is updated, and the user takes that commit back, then pulls it by hand
    And the repository's remote has a commit the main checkout lacks
    When the repository is updated
    Then the repository's update has succeeded
    And the main checkout is at the remote's commit

  Scenario: The commits git remembers for the user's next command stay the same
    Given a workspace of its own handed over to its agent services
    And the user has fetched the remote's HEAD by name and reset away a commit of their own
    And the repository's remote has a commit the main checkout lacks
    When the repository is updated
    Then the repository's update has succeeded
    And the main checkout is at the remote's commit
    And FETCH_HEAD and ORIG_HEAD are as they were

  Scenario: An update runs no git hooks
    Given a workspace of its own handed over to its agent services
    And the main checkout has the hooks post-merge and reference-transaction
    And the repository's remote has a commit the main checkout lacks
    When the repository is updated
    Then the main checkout is at the remote's commit
    And neither hook has run

  Scenario: An update moves the branch even where the user's git would squash
    Given a workspace of its own handed over to its agent services
    And the user's git squashes merges into the branch checked out
    And the repository's remote has a commit that moves the plugin to version 1.0.1
    When the repository is updated
    Then the main checkout is at the remote's commit
    And the main checkout has no uncommitted change

  Scenario: A commit whose Git LFS file cannot be downloaded leaves the main checkout alone
    Given a workspace of its own handed over to its agent services
    And the repository's remote has a commit with a Git LFS file whose content is missing
    When the repository is updated
    Then the update fails, saying "could not fast-forward the main checkout"
    And the main checkout is still at its old commit
    And the main checkout has no uncommitted change
