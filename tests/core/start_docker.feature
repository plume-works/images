Feature: Starting a Docker engine in a CI job
  A CI job's container runs no systemd, so the job starts the engine itself with start-docker.

  Scenario Outline: The Docker command-line tools
    Given a privileged container with a volume for the engine
    Then <command> reports its version

    Examples:
      | command        |
      | docker         |
      | docker buildx  |
      | docker compose |

  Scenario: Dev may use the engine
    Given a privileged container with a volume for the engine
    Then dev is in the docker group

  Scenario: The engine is ready once start-docker returns
    Given a privileged container with a volume for the engine
    And no engine is running
    When root runs start-docker
    Then the engine answers

  Scenario Outline: A second start-docker leaves the engine alone
    Given an engine of its own started with start-docker
    When <user> runs start-docker
    Then the same engine is still running

    Examples:
      | user |
      | root |
      | dev  |

  Scenario Outline: The engine runs containers
    Given an engine started with start-docker
    Then <who> can run a container to completion

    Examples:
      | who                      |
      | root                     |
      | dev                      |
      | root with a memory limit |

  Scenario: Container logs and the build cache are limited
    Given an engine started with start-docker
    Then a new container's log is limited to 3 files of 10 MB
    And the build cache is limited to 10 GiB

  Scenario Outline: A start-docker that cannot work says why
    When start-docker runs <where>
    Then it fails, saying "<reason>"

    Examples:
      | where                                                  | reason                                     |
      | with its storage on the container's overlay filesystem | mount a volume at /var/lib/docker          |
      | in a container that is not privileged                  | run it with --privileged                   |
      | with an engine that exits at once                      | dockerd exited before the engine was ready |
