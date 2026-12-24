"""The ruling procedures' own checks and handovers, run on the real Tactus runtime with fake Papyrus tools and a scripted agent (no model, no network).

Gherkin (observable behaviour; the executable checks are below):

  Scenario: A clean copy edit hands the story to the finish
    Given a ruling story the fact checker saved last
    When the copy edit saves a version whose editorial check has no error
    Then the Copy-edit step is closed by the copy editor by name

  Scenario: A copy edit that leaves an error, or whose check does not finish, hands nothing over
    Then the run fails and no step is closed

  Scenario: The citation check of the finish does not start another copy edit
    Given a ruling story whose newest version the copy editor or the finisher saved
    When the copy edit is woken
    Then it does nothing and calls no agent

  Scenario: The finish may put a link on words, and changes no word
    When the finish saves a version that only links words the story has
    Then the run succeeds
    But a version that changes a word or the front matter fails the run

  Scenario: The finish closes the draft step once the ruling has saved text
    When the finish has run on a ruling whose newest version has text
    Then the Write-the-draft step is closed by the finisher by name, and not when the text is empty

  Scenario: The finish leaves alone what is not its own
    Then it does nothing for a story outside rulings, a published one, or one it already finished

  Scenario: A consolidated decision gets one story, however many copies of its opinion arrive
    Given a story of the decision, made from the copy filed under another of its proceeding numbers
    When the analysis starts from this copy
    Then it links the copy to that story and drafts nothing

  Scenario: Two decisions with one caption are two stories
    Given a story at the caption's address with other proceeding numbers, or with another decision date
    Then the analysis drafts a new story at the caption address with its first proceeding number

  Scenario: A story that may be the same decision is a person's question
    Given a story at the caption's address that records no proceeding number
    Then the run fails and drafts nothing
"""

from __future__ import annotations

import contextlib
import json
import re
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from papyrus_content.procedure_runner_child import run

REPOSITORY = Path(__file__).resolve().parent.parent
TOOLS_MODULE = "papyrus_newsroom.tactus_tools"
FACT_CHECKER, COPY_EDITOR, FINISHER = "Ruling fact-checker (Tactus)", "Ruling copy editor (Tactus)", "Ruling finisher (Tactus)"
AGENT_LOOP = re.compile(r"local function work_until_done_then_report\(agent, first_message\)\n.*?\nend\n", re.DOTALL)
SCRIPTED_LOOP = """local function work_until_done_then_report(agent, first_message)
    return Tool.get("scripted_agent")({message = first_message})
end
"""
SCRIPTED_TOOLSET = f"""
Toolset "scripted_agent" {{
    type = "plugin",
    modules = {{"{TOOLS_MODULE}"}}
}}
"""


class Newsroom:
    """One story and the tools the procedures call themselves. ``work`` is what the agent does to it."""

    def __init__(self, *, section="rulings", stage="reporting", author=FACT_CHECKER, body="A mark that is likely to confuse is refused.", work=None, report=None, check=None):
        self.section, self.stage, self.body, self.front_matter = section, stage, body, "{\"title\": \"A ruling\"}"
        self.versions = [("story-v1", author)]
        self.work, self.report = work or (lambda newsroom: None), report or {}
        self.check = {"status": "checked", "findings": [], "violations": 0, "reviews": 0, **(check or {})}
        self.closed, self.agent_messages = [], []

    def save(self, author, body=None):
        self.body = body if body is not None else self.body
        self.versions.insert(0, (f"story-v{len(self.versions) + 1}", author))

    def tools(self) -> types.ModuleType:
        newsroom, module = self, types.ModuleType(TOOLS_MODULE)

        def papyrus_find_story(story: str) -> dict:
            """Find a story."""
            return {"found": True, "section": newsroom.section, "stage": newsroom.stage, "versionId": newsroom.versions[0][0], "bodyMarkus": newsroom.body, "frontMatterJson": newsroom.front_matter}

        def papyrus_story_versions(story: str) -> list:
            """The versions, newest first."""
            return [{"id": version, "versionCreatedBy": author} for version, author in newsroom.versions]

        def papyrus_check_story_version(story: str = "", version: str = "", version_number: int = 0, wait_seconds: int = 10) -> dict:
            """The stored check."""
            return {"versionId": version, **newsroom.check}

        def papyrus_complete_story_step(story: str, step: str, note: str, author_label: str) -> dict:
            """Close a step."""
            newsroom.closed.append((step, author_label, note))
            return {"story": story, "step": step, "state": "done"}

        def scripted_agent(message: str) -> dict:
            """Stands in for the model."""
            newsroom.agent_messages.append(message)
            newsroom.work(newsroom)
            return {"output": newsroom.report}

        for tool in (papyrus_find_story, papyrus_story_versions, papyrus_check_story_version, papyrus_complete_story_step, scripted_agent):
            tool.__module__ = TOOLS_MODULE
            setattr(module, tool.__name__, tool)
        return module


@contextlib.contextmanager
def fake_module(module: types.ModuleType):
    """The procedures load their tools by module name. Only that one entry is swapped: the runtime imports other modules while it runs, and they must stay loaded."""
    real = sys.modules.get(TOOLS_MODULE)
    sys.modules[TOOLS_MODULE] = module
    try:
        yield
    finally:
        del sys.modules[TOOLS_MODULE]
        if real is not None:
            sys.modules[TOOLS_MODULE] = real


def run_procedure(name: str, newsroom: Newsroom) -> dict:
    source, replaced = AGENT_LOOP.subn(lambda _match: SCRIPTED_LOOP, (REPOSITORY / "procedures" / name).read_text(encoding="utf-8"))
    assert replaced == 1, f"{name} has no agent loop to script"
    module = newsroom.tools()
    with tempfile.TemporaryDirectory() as folder, fake_module(module), mock.patch.dict("os.environ", {"OPENAI_API_KEY": "unused-no-model-is-called"}):
        path = Path(folder) / name
        path.write_text(source.replace("local done = require", SCRIPTED_TOOLSET + "\nlocal done = require", 1), encoding="utf-8")
        return run(path, {"story": "story", "step": "any", "state": "done", "actorKind": "agent"})


CAPTION_READER = re.compile(r"local function identify_decision\(first_page_text\)\n.*?\nend\n", re.DOTALL)
SCRIPTED_CAPTION_READER = """local function identify_decision(first_page_text)
    return Tool.get("scripted_caption_reader")({first_page_text = first_page_text})
end
"""
CAPTION_READER_TOOLSET = SCRIPTED_TOOLSET.replace("scripted_agent", "scripted_caption_reader")
QT_ADDRESS, QT_NUMBERS, QT_DATE = "in-re-qt-imaging-inc", ["Serial No. 98414157", "98414186"], "2026-12-07"


class Board:
    """The stories the analysis can meet, by address, and what it does about them."""

    def __init__(self, *stories: dict, already_cited_by=()):
        self.stories = {story["slug"]: story for story in stories}
        self.already_cited_by = list(already_cited_by)
        self.links, self.agent_messages, self.captions_read = [], [], []

    def tools(self) -> types.ModuleType:
        board, module = self, types.ModuleType(TOOLS_MODULE)

        def papyrus_fetch_pdf_text(url: str, first_page: int = 1, last_page: int = 0) -> dict:
            """The opinion's pages."""
            return {"url": url, "pageCount": 24, "pages": [{"page": first_page, "text": "In re QT Imaging, Inc. Serial Nos. 98414157 and 98414186 (consolidated)"}]}

        def papyrus_stories_citing_source(reference: str) -> list:
            """The stories linked to a Reference."""
            return board.already_cited_by

        def papyrus_find_story(story: str) -> dict:
            """Find a story."""
            return {"found": True, **board.stories[story]} if story in board.stories else {"found": False, "story": story}

        def papyrus_link_story_reference(story: str, reference: str, author_label: str, role: str = "", note: str = "", citation_key: str = "") -> dict:
            """Link a Reference."""
            board.links.append((story, reference, role))
            return {"outcome": "created"}

        def scripted_caption_reader(first_page_text: str) -> dict:
            """Stands in for the model that reads the caption."""
            board.captions_read.append(first_page_text)
            return {"output": {"caption_address": QT_ADDRESS, "proceeding_numbers": QT_NUMBERS, "decision_date": QT_DATE}}

        def scripted_agent(message: str) -> dict:
            """Stands in for the analyst."""
            board.agent_messages.append(message)
            return {"output": {"story": "new-story", "version_id": "new-story-v3", "title": "A lesson", "precedent_or_pattern": "A pattern", "suggested_stars": 3, "stars_reason": "Useful", "uncertain_points": []}}

        for tool in (papyrus_fetch_pdf_text, papyrus_stories_citing_source, papyrus_find_story, papyrus_link_story_reference, scripted_caption_reader, scripted_agent):
            tool.__module__ = TOOLS_MODULE
            setattr(module, tool.__name__, tool)
        return module


def story_at(slug: str, *, stage="reporting", **front_matter) -> dict:
    return {"lineageId": f"story-at-{slug}", "slug": slug, "stage": stage, "section": "rulings", "versionId": f"story-at-{slug}-v2", "frontMatterJson": json.dumps(front_matter)}


def analyze(board: Board, **inputs) -> dict:
    source = (REPOSITORY / "procedures" / "ttab_ruling_analysis.tac").read_text(encoding="utf-8")
    for pattern, scripted in ((AGENT_LOOP, SCRIPTED_LOOP), (CAPTION_READER, SCRIPTED_CAPTION_READER)):
        source, replaced = pattern.subn(lambda _match, scripted=scripted: scripted, source)
        assert replaced == 1, "the analysis has no agent call to script"
    source = source.replace("local done = require", SCRIPTED_TOOLSET + CAPTION_READER_TOOLSET + "\nlocal done = require", 1)
    with tempfile.TemporaryDirectory() as folder, fake_module(board.tools()), mock.patch.dict("os.environ", {"OPENAI_API_KEY": "unused-no-model-is-called"}):
        path = Path(folder) / "ttab_ruling_analysis.tac"
        path.write_text(source, encoding="utf-8")
        return run(path, {"proceeding": "98414186", "opinion_url": "https://example.com/98414186/EXA_15.pdf", "reference": "copy-98414186", **inputs})


class RulingAnalysisTest(unittest.TestCase):
    def assert_drafts_at(self, address, board, **inputs):
        outcome = analyze(board, **inputs)
        self.assertTrue(outcome["success"], outcome["error"])
        self.assertEqual("new-story", outcome["output"]["story"])
        self.assertEqual([], board.links)
        self.assertIn(f"Address for a new story: {address}\n", board.agent_messages[0])

    def assert_adds_nothing(self, board, links):
        outcome = analyze(board)
        self.assertTrue(outcome["success"], outcome["error"])
        self.assertEqual(f"story-at-{QT_ADDRESS}", outcome["output"]["story"])
        self.assertEqual([], board.agent_messages)
        self.assertEqual(links, board.links)
        return outcome["output"]

    def test_the_second_copy_of_a_consolidated_opinion_is_linked_and_not_drafted(self):
        for numbers in ("Serial Nos. 98414157 and 98414186", "Serial No. 98414157"):
            board = Board(story_at(QT_ADDRESS, title="QT", proceedingNumber=numbers, decisionDate=QT_DATE))
            output = self.assert_adds_nothing(board, [(f"story-at-{QT_ADDRESS}", "copy-98414186", "based_on")])
            self.assertIsNone(output.get("run_outcome"))

    def test_a_story_at_the_numbered_address_is_found_too(self):
        board = Board(story_at(QT_ADDRESS, proceedingNumber="Serial No. 90000001", decisionDate="2025-01-02"), story_at(f"{QT_ADDRESS}-98414157", proceedingNumber="98414157", decisionDate=QT_DATE))
        outcome = analyze(board)
        self.assertTrue(outcome["success"], outcome["error"])
        self.assertEqual(f"story-at-{QT_ADDRESS}-98414157", outcome["output"]["story"])
        self.assertEqual([], board.agent_messages)

    def test_a_published_or_spiked_story_is_not_touched(self):
        for stage in ("published", "spiked"):
            board = Board(story_at(QT_ADDRESS, stage=stage, proceedingNumber="98414157", decisionDate=QT_DATE))
            output = self.assert_adds_nothing(board, [])
            self.assertEqual(("nothing", "decision_already_has_a_story"), (output["run_outcome"], output["run_outcome_reason"]))

    def test_a_decision_with_no_story_is_drafted_at_its_caption_address(self):
        self.assert_drafts_at(QT_ADDRESS, Board())

    def test_another_decision_with_the_same_caption_is_drafted_at_a_numbered_address(self):
        for other in ({"proceedingNumber": "Serial No. 97674016", "decisionDate": QT_DATE}, {"proceedingNumber": "Serial No. 98414157", "decisionDate": "2025-03-04"}):
            self.assert_drafts_at(f"{QT_ADDRESS}-98414157", Board(story_at(QT_ADDRESS, **other)))

    def test_a_story_that_records_no_number_stops_the_run_for_a_person(self):
        board = Board(story_at(QT_ADDRESS))
        outcome = analyze(board)
        self.assertFalse(outcome["success"])
        self.assertIn("a person decides", outcome["error"])
        self.assertEqual(([], []), (board.agent_messages, board.links))

    def test_a_given_story_or_a_reference_that_has_one_skips_the_check(self):
        for board, inputs in ((Board(), {"story": "given-story"}), (Board(already_cited_by=[{"storyLineageId": "its-story"}]), {})):
            self.assert_drafts_at("from the caption", board, **inputs)
            self.assertEqual([], board.captions_read)


COPY_EDIT_REPORT = {"version": "story-v2", "remaining_findings": [], "changed_fact_findings": [], "changed_fact_count": 0}
FINISH_REPORT = {"closed": ["concepts"], "left_open": []}


class RulingCopyEditTest(unittest.TestCase):
    def edited(self, **newsroom):
        room = Newsroom(work=lambda each: each.save(COPY_EDITOR), report=COPY_EDIT_REPORT, **newsroom)
        return room, run_procedure("ruling_copy_edit.tac", room)

    def test_a_clean_copy_edit_closes_its_step_by_name(self):
        room, outcome = self.edited(check={"violations": 1, "reviews": 2, "findings": [{"severity": "warning", "status": "violation"}]})
        self.assertTrue(outcome["success"], outcome["error"])
        self.assertEqual([("copy_edit", COPY_EDITOR)], [step[:2] for step in room.closed])
        self.assertIn("story-v2", room.closed[0][2])
        self.assertEqual("story-v2", outcome["output"]["version"])

    def test_an_error_finding_that_survives_fails_the_run_and_closes_nothing(self):
        room, outcome = self.edited(check={"violations": 1, "findings": [{"severity": "error", "status": "violation", "message": "Stale name"}]})
        self.assertFalse(outcome["success"])
        self.assertIn("Stale name", outcome["error"])
        self.assertEqual([], room.closed)

    def test_a_check_that_did_not_finish_fails_the_run_and_closes_nothing(self):
        room, outcome = self.edited(check={"status": "pending"})
        self.assertFalse(outcome["success"])
        self.assertIn("did not finish (pending)", outcome["error"])
        self.assertEqual([], room.closed)

    def test_a_version_already_copy_edited_or_finished_is_left_alone(self):
        for author in (COPY_EDITOR, FINISHER):
            room, outcome = self.edited(author=author)
            self.assertTrue(outcome["success"], outcome["error"])
            self.assertEqual(("nothing", "already_copy_edited"), (outcome["output"]["run_outcome"], outcome["output"]["run_outcome_reason"]))
            self.assertEqual(([], []), (room.agent_messages, room.closed))


class RulingFinishTest(unittest.TestCase):
    def finished(self, **newsroom):
        room = Newsroom(**{"author": COPY_EDITOR, "report": FINISH_REPORT, **newsroom})
        return room, run_procedure("ruling_finish.tac", room)

    def test_a_link_on_existing_words_is_allowed(self):
        linked = "A mark that is [likely to confuse](/commentary/likelihood-of-confusion/) is refused."
        room, outcome = self.finished(work=lambda each: each.save(FINISHER, linked))
        self.assertTrue(outcome["success"], outcome["error"])
        self.assertEqual("story-v2", outcome["output"]["version"])

    def test_a_changed_word_fails_the_run(self):
        _, outcome = self.finished(work=lambda each: each.save(FINISHER, "A mark that is likely to confuse is allowed."))
        self.assertFalse(outcome["success"])
        self.assertIn("changed more than a link", outcome["error"])

    def test_a_link_to_another_site_fails_the_run(self):
        _, outcome = self.finished(work=lambda each: each.save(FINISHER, "A mark that is [likely to confuse](https://example.com/) is refused."))
        self.assertFalse(outcome["success"])

    def test_changed_front_matter_fails_the_run(self):
        def work(each):
            each.save(FINISHER)
            each.front_matter = "{\"title\": \"Another title\"}"

        _, outcome = self.finished(work=work)
        self.assertFalse(outcome["success"])

    def test_the_draft_step_is_closed_by_name_once_the_ruling_has_text(self):
        room, outcome = self.finished()
        self.assertTrue(outcome["success"], outcome["error"])
        self.assertEqual([("draft", FINISHER)], [(step, author) for step, author, _ in room.closed])
        self.assertIn("story-v1", room.closed[0][2])

    def test_the_draft_step_stays_open_when_the_ruling_has_no_text(self):
        room, outcome = self.finished(body="  \n")
        self.assertTrue(outcome["success"], outcome["error"])
        self.assertEqual([], room.closed)

    def test_the_agent_is_told_to_record_the_citation_check_only_when_the_text_changed_after_the_fact_check(self):
        room, _ = self.finished()
        self.assertIn("record the citation check again for the final version, even if you save none", room.agent_messages[0])
        room, _ = self.finished(author=FACT_CHECKER)
        self.assertIn("only if you save a version", room.agent_messages[0])

    def test_what_is_not_its_own_is_left_alone(self):
        for newsroom, reason in (({"section": "commentary"}, "not_a_ruling"), ({"stage": "published"}, "not_in_development"), ({"author": FINISHER}, "already_finished")):
            room, outcome = self.finished(**newsroom)
            self.assertTrue(outcome["success"], outcome["error"])
            self.assertEqual(("nothing", reason), (outcome["output"]["run_outcome"], outcome["output"]["run_outcome_reason"]))
            self.assertEqual([], room.agent_messages)


if __name__ == "__main__":
    unittest.main()
