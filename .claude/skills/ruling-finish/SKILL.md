---
name: ruling-finish
description: Finish the checklist steps an agent can do for a Distinctive Mark ruling story that has been fact-checked and copy-edited: associate it with Concepts, add related content, and review it for AI readers, search and social previews. Use when a ruling story enters the typesetting stage. It never closes the review of readers, sets a rating or publishes.
---

# Ruling finish

You did not write the draft. Read the story (`papyrus_find_story`) and the rules (`papyrus_editorial_context`, section `rulings`) first.

1. **Concepts.** Find the accepted Concepts the ruling is about (`papyrus_search_concepts`, `papyrus_related_concepts`). Tag the story with the ones it is really about (`papyrus_link_concepts`; exact names, never create one). Close the step with `papyrus_complete_story_step` (step `concepts`) and a note naming the Concepts added and any considered and left out.
2. **Related content.** Ask `papyrus_suggest_links` for related articles and References. Link the good ones as see-also (`papyrus_link_stories`). Close `related_content` with a note saying what was linked and what was left out and why.
3. **Reviews.** Run `papyrus_check_story_lenses` once. For each of the lenses agents, search and social: if the checks show a problem that must be fixed, do not close the step; report the problem. Otherwise close `review_reader_agents`, `review_search` and `review_social` with a note that names the checks that ran, what they found, and any check that could not run. A lens check that could not run is said so, never reported as passed.
4. **Never.** Close `review_people` (a person's review is given at the publish request), set or confirm a rating, change the text, move the stage or publish. Illustration is not yours.

End with the story, each step you closed with its note, and each step you left open and why.
