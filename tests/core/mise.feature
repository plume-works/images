Feature: Repository tools from mise.toml
  A repository chooses its own tools, and they win over the image's wherever the repository is checked out.

  Scenario Outline: Tools installed by mise come first on PATH
    Given a container of the core image
    Then an interactive shell of <user> looks for tools first in the mise tools of dev, then of root

    Examples:
      | user                 |
      | root                 |
      | dev                  |
      | a fresh login of dev |

  Scenario: sudo does not run a repository's tools
    Given a container of the core image
    Then tools installed by mise are not on sudo's PATH

  Scenario Outline: A repository's tools win in its checkout, and only there
    Given dev and root have each installed jq 1.7.1 from a checkout's mise.toml, with no terminal to answer questions
    Then <user> gets jq 1.7.1 inside the checkout
    And <user> gets the image's jq, not 1.7.1, outside it

    Examples:
      | user |
      | dev  |
      | root |

  Scenario: A new login still trusts the checkout
    Given dev and root have each installed jq 1.7.1 from a checkout's mise.toml, with no terminal to answer questions
    Then a fresh login of dev gets jq 1.7.1 inside the checkout

  Scenario: Root's tools stay out of dev's home
    Given dev and root have each installed jq 1.7.1 from a checkout's mise.toml, with no terminal to answer questions
    Then the jq 1.7.1 of root is in the home of root
    And nothing in the home of dev belongs to root
