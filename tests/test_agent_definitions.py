"""The site's agent definitions are valid for the pinned Papyrus, so a bump that retires a stage or a wake fails here and not in the deploy.

Gherkin (observable behaviour; the executable checks are below):

  Scenario: The deploy would accept the site's agent definitions
    Given the agent definitions in "papyrus-site-agents"
    Then the pinned Papyrus reads them without a problem

  Scenario: The two ruling bots hand over through the checklist, not through board stages
    Then the fact check starts from a story entering reporting and names no next stage
    And the copy edit starts when the Fact-check step is closed by an agent
"""

from __future__ import annotations

import unittest
from pathlib import Path

import yaml
from papyrus_content.agent_definitions.definition import load_sets

REPOSITORY = Path(__file__).resolve().parent.parent
DEFINITIONS = REPOSITORY / "papyrus-site-agents"


class AgentDefinitionsTest(unittest.TestCase):
    def test_the_pinned_papyrus_reads_every_definition(self):
        loaded = load_sets(DEFINITIONS)
        problems = [f"{problem.definition} {problem.line}: {problem.message}" for problem in loaded.problems]
        self.assertEqual([], problems)

    def test_the_fact_check_starts_on_reporting_and_moves_nothing(self):
        wakes = yaml.safe_load((DEFINITIONS / "distinctive-ruling-fact-check.yaml").read_text(encoding="utf-8"))["wakes"]
        self.assertEqual({"stage": {"on": "reporting"}}, wakes)

    def test_the_copy_edit_starts_when_an_agent_closes_the_fact_check_step(self):
        wakes = yaml.safe_load((DEFINITIONS / "distinctive-ruling-copy-edit.yaml").read_text(encoding="utf-8"))["wakes"]
        self.assertEqual({"changes": [{"kind": "Item", "change": "step_changed", "filter": {"step": "fact_check", "state": "done", "actorKind": "agent"}}]}, wakes)


if __name__ == "__main__":
    unittest.main()
