"""The site's agent definitions are valid for the pinned Papyrus, so a bump that retires a stage or a wake fails here and not in the deploy.

Gherkin (observable behaviour; the executable checks are below):

  Scenario: The deploy would accept the site's agent definitions
    Given the agent definitions in "papyrus-site-agents"
    Then the pinned Papyrus reads them without a problem

  Scenario: The ruling bots hand over through the checklist, not through board stages
    Then the fact check starts from a story entering reporting and names no next stage
    And the copy edit starts when the Fact-check step is closed by an agent
    And the finish starts when the Copy-edit step is closed by an agent

  Scenario: The deploy can create the finish bot, switched off
    Then its definition names no automation, because a definition that names one is refused on a site that does not have it

  Scenario: No ruling agent may publish, schedule, move a stage or rate
    Then no definition asks for such an operation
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

    def test_the_fact_check_starts_when_a_ruling_enters_reporting_from_the_change_feed(self):
        wakes = yaml.safe_load((DEFINITIONS / "distinctive-ruling-fact-check.yaml").read_text(encoding="utf-8"))["wakes"]
        self.assertEqual({"changes": [{"kind": "Item", "change": "stage_entered", "filter": {"stage": "reporting"}}]}, wakes)

    def test_the_copy_edit_starts_when_an_agent_closes_the_fact_check_step(self):
        wakes = yaml.safe_load((DEFINITIONS / "distinctive-ruling-copy-edit.yaml").read_text(encoding="utf-8"))["wakes"]
        self.assertEqual({"changes": [{"kind": "Item", "change": "step_changed", "filter": {"step": "fact_check", "state": "done", "actorKind": "agent"}}]}, wakes)

    def test_the_finish_starts_when_an_agent_closes_the_copy_edit_step_and_names_no_automation(self):
        definition = yaml.safe_load((DEFINITIONS / "distinctive-ruling-finish.yaml").read_text(encoding="utf-8"))
        self.assertEqual({"changes": [{"kind": "Item", "change": "step_changed", "filter": {"step": "copy_edit", "state": "done", "actorKind": "agent"}}]}, definition["wakes"])
        self.assertNotIn("automation", definition)

    def test_no_ruling_agent_asks_to_publish_schedule_move_a_stage_or_rate(self):
        allowed = {
            "stories_check_version", "stories_complete_step", "stories_create", "stories_link_concepts", "stories_link_reference", "stories_link_related", "stories_open_assignment",
            "stories_record_citation_check", "stories_record_research", "stories_register_source", "stories_save_version", "stories_set_slug", "ratings_suggest",
        }
        for path in DEFINITIONS.glob("*.yaml"):
            asked = set(yaml.safe_load(path.read_text(encoding="utf-8"))["operations"])
            self.assertEqual(set(), asked - allowed, path.name)


if __name__ == "__main__":
    unittest.main()
