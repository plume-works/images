Feature: Git and the coding agents in the core image
  Credentials come only from whoever runs the image, and nothing in it updates itself.

  Scenario Outline: Git takes its GitHub credential from the environment
    Given a container of the core image
    Then git, run by <user>, obtains its GitHub credential from <variable>

    Examples:
      | user | variable     |
      | root | GH_TOKEN     |
      | root | GITHUB_TOKEN |
      | dev  | GH_TOKEN     |
      | dev  | GITHUB_TOKEN |

  Scenario Outline: Git without a token fails rather than asking for one
    Given a container of the core image
    Then git, run by <user> without a token, obtains no GitHub credential and does not hang

    Examples:
      | user |
      | root |
      | dev  |

  Scenario Outline: The coding agents come bare
    Given a container of the core image
    Then Claude Code has no MCP servers, plugins or sign-in for <user>
    And OpenCode has no MCP servers, plugins or sign-in for <user>

    Examples:
      | user |
      | root |
      | dev  |

  Scenario Outline: Nothing updates itself, however a shell is entered
    Given a container of the core image
    Then Claude Code refuses to update itself for <user>
    And OpenCode skips its update check for <user>
    And mise refuses to update itself for <user>

    Examples:
      | user                 |
      | root                 |
      | dev                  |
      | a fresh login of dev |

  Scenario: Claude Code does not update itself even with an empty environment
    Given a container of the core image
    Then Claude Code refuses to update itself with an empty environment
