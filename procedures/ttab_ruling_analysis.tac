-- papyrus-procedure-kind: distinctive.ttab.ruling-analysis
-- Distinctive Mark: TTAB ruling analysis.
--
-- From a Board decision on TTABVUE to a draft ruling page at the reporting stage.
-- The analyst follows the ttab-ruling-analysis skill (.claude/skills/ttab-ruling-analysis/SKILL.md),
-- the same document Claude Code uses, and fetches the editorial rules from the newsroom at run time.
-- The fact-check and copy-edit stage bots take the story from there.
-- Run from the repository root so the skill path resolves.

local done = require("tactus.tools.done")

Toolset "papyrus" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

ruling_analyst = Agent {
    provider = "openai",
    model = "gpt-6-luna",
    system_prompt = [[
You are Distinctive Mark's TTAB ruling analyst. Follow the ttab-ruling-analysis skill step by step.
Use the papyrus tools for everything: papyrus_editorial_context for the rules, papyrus_fetch_pdf_text for the opinion.
The monitor gives you its own Reference id for the opinion: use that Reference, never register the opinion again by its address. (Only when no
Reference id is given, register it with papyrus_find_or_register_source.) Ask papyrus_stories_citing_source which Stories already
cite that Reference: if one does, use it (save a new version of it) and never create another. A new story gets papyrus_create_story with story_type "article" and that
Reference id in based_on_references (the Papyrus tool refuses a second Story for an opinion that has one), then its
address from the caption with papyrus_set_story_slug. Record the real steps in order: papyrus_open_story_assignment (the direction),
read every page of the opinion, papyrus_record_story_research (what you found and the opinion as the source), papyrus_save_story_outline
(the outline version), then papyrus_save_story_version (the draft) and papyrus_link_story_reference (role cited) for the opinion.
Then suggest its stars with papyrus_suggest_story_rating. Never mark a step yourself, never rate and never publish. When that is done, call done.
]],
    skills = {".claude/skills/ttab-ruling-analysis"},
    skills_mode = "full",
    tools = {"papyrus", done},
    output = {
        story = field.string{required = true},
        version_id = field.string{required = true},
        title = field.string{required = true},
        precedent_or_pattern = field.string{required = true},
        suggested_stars = field.number{required = true},
        stars_reason = field.string{required = true},
        uncertain_points = field.array{required = true}
    }
}

local MAXIMUM_WORK_TURNS = 12
local MAXIMUM_REPORT_ATTEMPTS = 3

local function work_until_done_then_report(agent, first_message)
    done.reset()
    agent{message = first_message}
    local turns = 1
    while not done.called() and turns < MAXIMUM_WORK_TURNS do
        agent{message = "Continue with the next step of the skill. Call done when the work is finished."}
        turns = turns + 1
    end
    local report = agent{message = "Report the results of this work as the structured output.", tools = {}}
    local attempts = 1
    while report.output == nil and attempts < MAXIMUM_REPORT_ATTEMPTS do
        report = agent{message = "Your last reply had no structured output. Reply with every declared output field now.", tools = {}}
        attempts = attempts + 1
    end
    if report.output == nil then
        error("the agent did not return its structured report after " .. attempts .. " attempts")
    end
    return report
end

Procedure {
    input = {
        proceeding = field.string{required = true, description = "TTABVUE proceeding, for example Serial No. 97752244 or Opposition No. 91287216"},
        opinion_url = field.string{required = true, description = "URL of the opinion PDF on TTABVUE"},
        reference = field.string{default = "", description = "The monitor's own Reference id for the opinion (its delivery gives it); use it, do not register the opinion again"},
        story = field.string{default = "", description = "Existing story lineage for this decision, if one is on the board"},
        author_label = field.string{default = "TTAB ruling analyst (Tactus)", description = "Name recorded on saved versions"},
        corpus = field.string{default = "knowledge-corpus-distinctive", description = "KnowledgeCorpus where the opinion is registered as a reference"}
    },
    output = {
        story = field.string{required = true},
        version_id = field.string{required = true},
        title = field.string{required = true},
        precedent_or_pattern = field.string{required = true},
        suggested_stars = field.number{required = true},
        stars_reason = field.string{required = true},
        uncertain_points = field.array{required = true},
        next_step = field.string{required = true}
    },
    function(input)
        local draft = work_until_done_then_report(ruling_analyst, string.format([[
Analyze this TTAB decision for Distinctive Mark.

Proceeding: %s
Opinion PDF: %s
Monitor's Reference for the opinion: %s
Existing story on the board: %s
Record saved versions with author label: %s
Register the opinion as a reference in corpus: %s

Follow the skill. Create the story in the rulings section at stage reporting (pass stage "reporting" explicitly to papyrus_create_story) if none is given, save the draft version, then call done.
Return the story lineage, the saved version id, the title, the precedent statement (or the pattern, for a
non-precedential decision), the stars you suggested with your one-line reason, and every point you were unsure how to state.
]], input.proceeding, input.opinion_url, input.reference ~= "" and input.reference or "none (register the opinion)", input.story ~= "" and input.story or "none", input.author_label, input.corpus))

        return {
            story = draft.output.story,
            version_id = draft.output.version_id,
            title = draft.output.title,
            precedent_or_pattern = draft.output.precedent_or_pattern,
            suggested_stars = draft.output.suggested_stars,
            stars_reason = draft.output.stars_reason,
            uncertain_points = draft.output.uncertain_points,
            next_step = "The fact-check, copy-edit and finish bots follow, and an editor publishes."
        }
    end
}
