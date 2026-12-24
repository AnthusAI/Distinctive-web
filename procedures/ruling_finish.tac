-- papyrus-procedure-kind: distinctive.ruling.finish
-- Distinctive Mark: ruling finish.
--
-- Runs when the Copy-edit step of a ruling story is closed by an agent, which only the ruling copy edit does (agent definition
-- distinctive-ruling-finish, a wake from the Item change feed). The wake names the checklist step, not a version, so the run reads the story's
-- newest version itself. It does nothing for a story outside the rulings section, past review, or already finished. Follows the ruling-finish
-- skill (.claude/skills/ruling-finish/SKILL.md): Concepts, related content, the citation check of the final text, and the reviews for AI readers,
-- search and social previews, each recorded on the checklist by this agent. It may put a link on words the story already has and changes no word:
-- this file compares the text before and after and fails the run on any other change.
-- It also closes the Write-the-draft step, by name, once the ruling has saved text: the ruling analysis may not mark a step itself, and nothing else
-- closes it, so without this a ruling never reaches the review stage.
-- It never closes the review of readers, never rates, never moves the stage and never publishes.
-- Run from the repository root so the skill path resolves.

Toolset "papyrus_find_story" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

Toolset "papyrus_story_versions" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

Toolset "papyrus_complete_story_step" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

local done = require("tactus.tools.done")

Toolset "papyrus" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

ruling_finisher = Agent {
    provider = "openai",
    model = "gpt-6-luna",
    system_prompt = [[
You are Distinctive Mark's ruling finisher. The draft is already fact-checked and copy-edited, and you did not write it.
Follow the ruling-finish skill step by step. Use the papyrus tools for everything: papyrus_find_story and papyrus_editorial_context to read;
papyrus_search_concepts, papyrus_related_concepts and papyrus_link_concepts for Concepts; papyrus_suggest_links, papyrus_link_story_reference and
papyrus_link_stories for related content, with papyrus_save_story_version only to put a link on words the story already has;
papyrus_story_citation_worklist, papyrus_fetch_pdf_text and papyrus_record_story_citation_check to record the citation check of the final text when
you are told to; papyrus_check_story_lenses for the reviews; and papyrus_complete_story_step to close each step you did, with its findings.
Never change a word of the text. Never close the review of readers, never skip a step, never rate, never change the stage, never publish.
When finished, call done.
]],
    skills = {".claude/skills/ruling-finish"},
    skills_mode = "full",
    tools = {"papyrus", done},
    output = {
        closed = field.array{required = true, description = "Each step closed, with its note"},
        left_open = field.array{required = true, description = "Each step left open, with why"}
    }
}

local MAXIMUM_WORK_TURNS = 12
local MAXIMUM_REPORT_ATTEMPTS = 3
local COPY_EDITOR_LABEL = "Ruling copy editor (Tactus)"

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

-- The versions tool lists the newest first; its list reaches Lua counted from 0 or from 1.
local function newest_version_author(story)
    local versions = Tool.get("papyrus_story_versions")({story = story})
    return (versions[0] or versions[1]).versionCreatedBy
end

-- The text as a reader reads it: a link to a page of this site is reduced to its words, and white space at the end is ignored.
local function words_of(body)
    local text = string.gsub(body, "%[([^%[%]]+)%]%(/[^%)%s]*%)", "%1")
    text = string.gsub(text, "%s+$", "")
    return text
end

local function nothing_to_do(version, reason)
    return {
        version = version,
        hold = false,
        reason = "",
        closed = {},
        left_open = {},
        run_outcome = "nothing",
        run_outcome_reason = reason
    }
end

Procedure {
    input = {
        story = field.string{required = true, description = "Story lineage id, from the wake"},
        version = field.string{default = "", description = "The row the change was made on, from the wake: here the checklist step's, not a story version"},
        change = field.string{default = ""},
        what = field.string{default = ""},
        step = field.string{default = ""},
        state = field.string{default = ""},
        actorKind = field.string{default = ""},
        versionNumber = field.number{default = 0},
        stage = field.string{default = ""},
        runKey = field.string{default = ""},
        automationId = field.string{default = ""},
        hop = field.number{default = 0},
        author_label = field.string{default = "Ruling finisher (Tactus)", description = "Name recorded on the steps it closes and a version it saves"}
    },
    output = {
        version = field.string{required = true},
        hold = field.boolean{required = true},
        reason = field.string{required = true},
        closed = field.array{required = true},
        left_open = field.array{required = true},
        run_outcome = field.string{description = "nothing when there is nothing to finish; the runner records it"},
        run_outcome_reason = field.string{description = "not_a_ruling, not_in_development or already_finished"}
    },
    function(input)
        local find_story = Tool.get("papyrus_find_story")
        local before = find_story({story = input.story})
        if not before.found or before.section ~= "rulings" then
            return nothing_to_do("", "not_a_ruling")
        end
        if before.stage ~= "reporting" and before.stage ~= "review" then
            return nothing_to_do(before.versionId, "not_in_development")
        end
        local newest_author = newest_version_author(input.story)
        if newest_author == input.author_label then
            return nothing_to_do(before.versionId, "already_finished")
        end

        local citation_check = "Record the citation check again only if you save a version."
        if newest_author == COPY_EDITOR_LABEL then
            citation_check = "The copy edit changed the text after the fact check, so record the citation check again for the final version, even if you save none."
        end

        local finished = work_until_done_then_report(ruling_finisher, string.format([[
Finish the checklist steps you can for story %s. Its newest version is %s.
%s
Record each step you close, and any version you save, with author label: %s.
Report each step you closed with its note, and each step you left open and why.
]], input.story, before.versionId, citation_check, input.author_label))

        local after = find_story({story = input.story})
        if words_of(after.bodyMarkus) ~= words_of(before.bodyMarkus) or after.frontMatterJson ~= before.frontMatterJson then
            error("The finish changed more than a link in story " .. input.story .. ": version " .. after.versionId
                .. " differs in its words or front matter from " .. before.versionId .. ". A person restores the earlier version.")
        end

        if string.find(after.bodyMarkus, "%S") then
            Tool.get("papyrus_complete_story_step")({
                story = input.story,
                step = "draft",
                note = "The ruling text is saved: version " .. after.versionId .. " was fact-checked and copy-edited.",
                author_label = input.author_label
            })
        end

        return {
            version = after.versionId,
            hold = false,
            reason = "",
            closed = finished.output.closed,
            left_open = finished.output.left_open
        }
    end
}
