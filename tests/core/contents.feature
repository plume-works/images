Feature: What the core image holds
  The image works as a CI job's container and as the root of every other image, and favours no user's setup.

  Scenario: The default user is root
    Given a container of the core image
    Then its default user is root

  Scenario Outline: The homes carry nothing of ours
    Agent settings, plugins, skills, MCP servers and credentials would all show up here.

    Given a container of the core image
    Then the home of <user> holds only shell start-up files

    Examples:
      | user |
      | root |
      | dev  |

  Scenario: The shared user dev
    Given a container of the core image
    Then dev is UID 1000 with bash and passwordless sudo

  Scenario Outline: Every tool answers, for every user
    Given a container of the core image
    Then <tool> reports its version to root and to dev
    And <tool> is outside the homes for root and for dev

    Examples:
      | tool     |
      | git      |
      | gh       |
      | git-lfs  |
      | python   |
      | python3  |
      | fish     |
      | mise     |
      | jq       |
      | tmux     |
      | btop     |
      | claude   |
      | opencode |

  Scenario: OpenCode is version 2
    That is the line whose server runs the web UI a workspace app proxies to.

    Given a container of the core image
    Then OpenCode is version 2

  Scenario Outline: Python is Ubuntu's own
    Given a container of the core image
    Then <command> is Ubuntu's Python

    Examples:
      | command |
      | python  |
      | python3 |

  Scenario Outline: Node.js is left to the repositories that need it
    Given a container of the core image
    Then <command> is not installed

    Examples:
      | command |
      | node    |
      | nodejs  |
      | npm     |
      | npx     |
