---
name: ruling-finish
description: Finish the checklist steps an agent can do for a Distinctive Mark ruling story that has been fact-checked and copy-edited, that is associate it with Concepts, link related content, keep its citation check true for the final text, and review it for AI readers, search and social previews. Use when a ruling story's Copy-edit step is done. It never changes a word, closes the review of readers, sets a rating or publishes. The same document guides Claude Code and the Tactus finish bot.
---

# Ruling finish

This skill is the finisher's procedure. You did not write the draft. The editorial rules are not in it: they live in the newsroom. Read the story (`papyrus_find_story`) and the rules (`papyrus_editorial_context`, section `rulings`) first, and follow the rules over anything you remember.

The story stays at its stage. An editor reviews, rates and publishes it. Bots never publish.

## Steps

Do them in this order: the links come before the citation check and the reviews, which are about the final text.

1. **Concepts.** Find the accepted Concepts the ruling is about (`papyrus_search_concepts`, `papyrus_related_concepts`). Tag the story with the ones it is really about (`papyrus_link_concepts`, target kind `story`; exact names, never create one). Close the step with `papyrus_complete_story_step` (step `concepts`) and a note naming the Concepts added and any considered and left out. The step is refused when no tag has a public page: leave it open and report the tags.

2. **Related content.** Ask `papyrus_suggest_links` for related articles and References.
   - A **Reference** that belongs: link it with `papyrus_link_story_reference`, role `see_also`.
   - A **story** that belongs: a link to a story is always two things, a hyperlink in the text and the stored relation. Read the other story with `papyrus_find_story`. It must be published and in the section `rulings`, `commentary` or `guides`; its address is `/<section>/<slug>/`. Find words already in this story that name what the other one is about, and put the link on them: `[those words](/commentary/the-slug/)`. Never add, remove or change a word, never link inside a quotation, a heading, a citation or an existing link. Save one version with every such link (`papyrus_save_story_version`: leave the front matter empty, which keeps it as it is; the whole body; a reason naming each link). Then store each relation with `papyrus_link_stories`. When no words fit, do not link that story, in the text or as a relation.
   - Close the step with `papyrus_complete_story_step` (step `related_content`) and a note saying what was linked and what was left out and why. It closes only when the links prove it; when it is refused, leave it open and report what is missing. Never skip it.

3. **Citation check.** The check is tied to the exact text, so a changed text needs it again. Do this when you saved a version in step 2 or when you were told to. Read every page of the opinion (`papyrus_fetch_pdf_text`, the `opinionUrl` in the front matter), ask for the worklist of the newest version (`papyrus_story_citation_worklist`), answer every source (`exists: confirmed`, `sourceKind` such as `official decision`, `primary: true`) and quote, word for word from the opinion, the line that supports each cited passage. Record it with `papyrus_record_story_citation_check`. Give each answer from the opinion, never from the draft. When a passage has no supporting line or a quote is refused twice, record nothing, change nothing and report the passage: a person decides.

4. **Reviews.** Run `papyrus_check_story_lenses` once, after the last version is saved. For each of the lenses agents, search and social: if the checks show a problem that must be fixed, leave the step open and report the problem. Otherwise close `review_reader_agents`, `review_search` and `review_social` with a note that names the checks that ran, what they found, and any check that could not run. A check that could not run is said so, never reported as passed. When the story has no picture yet, leave `review_social` open and say so: that review reads the picture with the title and description.

## Report

End with the story, each step you closed with its note, and each step you left open and why.

## Never

- Publish, schedule, or move the stage.
- Close `review_people`: a person reviews for readers.
- Set or confirm a rating.
- Skip a step or mark one not applicable.
- Change a word of the text or anything in the front matter.
- Make the picture. Illustration is not yours.
- Copy editorial rules into this skill: change them in the newsroom.
