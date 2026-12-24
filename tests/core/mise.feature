Feature: Repository tools from mise.toml
  A repository chooses its own tools, and they win over the image's wherever the repository is checked out.

  Scenario Outline: Tools installed by mise come first on PATH
    Given a container of the core image
    Then an interactive shell of <user> looks for tools in dev's, then root's, mise tools first

    Examples:
      | user                 |
      | root                 |
      | dev                  |
      | a fresh login of dev |

  Scenario: sudo does not run a repository's tools
    Given a container of the core image
    Then tools installed by mise are not on sudo's PATH

  Scenario Outline: A repository's tools win in its checkout, and only there
    Given dev and root have each installed the tools of a checkout, with no terminal to answer questions
    Then <user> gets the repository's tools inside the checkout
    And <user> gets the image's tools outside it

    Examples:
      | user |
      | dev  |
      | root |

  Scenario: A new login still trusts the checkout
    Given dev and root have each installed the tools of a checkout, with no terminal to answer questions
    Then a fresh login of dev gets the repository's tools inside the checkout

  Scenario: Root's tools stay out of dev's home
    Given dev and root have each installed the tools of a checkout, with no terminal to answer questions
    Then root's tools are in root's own home
    And nothing in dev's home belongs to root
