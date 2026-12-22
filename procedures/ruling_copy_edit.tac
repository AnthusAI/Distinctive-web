-- papyrus-procedure-kind: distinctive.ruling.copy-edit
-- Distinctive Mark: ruling copy edit.
--
-- Runs when the Fact-check step of a ruling story becomes done, which only the fact-check agent's recorded check does (agent definition
-- distinctive-ruling-copy-edit, a wake from the Item change feed). The wake names the checklist step, not a version, so the run reads the story's
-- newest version itself. It does nothing for a story outside the rulings section. Follows the ruling-copy-edit skill
-- (.claude/skills/ruling-copy-edit/SKILL.md) and fetches the editorial rules from the newsroom at run time.
-- When the final version's editorial check has no error, this run closes the Copy-edit step by name, which is what wakes the finish bot.
-- The finish bot records the citation check again for the final text, which wakes this run once more: a version a copy edit or a finish already
-- saved is left alone, with no model call.
-- It never changes the stage and never publishes. A fix that would change a legal fact, a check that did not finish, or an error finding that
-- survives ends the run failed, so Today lists it for a person.
-- Run from the repository root so the skill path resolves.

Toolset "papyrus_find_story" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

Toolset "papyrus_story_versions" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

Toolset "papyrus_check_story_version" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

Toolset "papyrus_complete_story_step" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

local done = require("tactus.tools.done")
local json = require("tactus.io.json")

Toolset "papyrus" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

ruling_copy_editor = Agent {
    provider = "openai",
    model = "gpt-6-luna",
    system_prompt = [[
You are Distinctive Mark's copy editor for TTAB ruling pages. The draft is already fact-checked.
Follow the ruling-copy-edit skill step by step. Use the papyrus tools for everything:
papyrus_editorial_context for the rules and house style, papyrus_story_versions and
papyrus_story_version to read the draft, papyrus_check_story_version to run the editorial checks, and
papyrus_save_story_version to record one revision only if something changed. Never change a legal
fact, holding, quotation, pin cite or citation. Never change the stage. Never close a checklist step. Never publish. When finished, call done.
]],
    skills = {".claude/skills/ruling-copy-edit"},
    skills_mode = "full",
    tools = {"papyrus", done},
    output = {
        version = field.string{required = true, description = "Final version id, or an empty string if nothing was saved"},
        remaining_findings = field.array{required = true},
        changed_fact_findings = field.array{required = true, description = "Findings whose fix would change a legal fact, left unfixed"},
        changed_fact_count = field.number{required = true, description = "How many findings were left unfixed because the fix would change a legal fact"}
    }
}

local MAXIMUM_WORK_TURNS = 12
local MAXIMUM_REPORT_ATTEMPTS = 3
local CHECK_WAIT_SECONDS = 60
local FINISHER_LABEL = "Ruling finisher (Tactus)"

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

local function error_findings(checked)
    local found = {}
    for _, finding in ipairs(json.decode(json.encode(checked.findings))) do
        if finding.severity == "error" and finding.status == "violation" then
            table.insert(found, finding)
        end
    end
    return found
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
        author_label = field.string{default = "Ruling copy editor (Tactus)", description = "Name recorded on saved versions"}
    },
    output = {
        version = field.string{required = true},
        hold = field.boolean{required = true},
        reason = field.string{required = true},
        remaining_findings = field.array{required = true},
        run_outcome = field.string{description = "nothing when the story is not a ruling; the runner records it"},
        run_outcome_reason = field.string{description = "not_a_ruling or already_copy_edited"}
    },
    function(input)
        local find_story = Tool.get("papyrus_find_story")
        local located = find_story({story = input.story})
        if not located.found or located.section ~= "rulings" then
            return {
                version = "",
                hold = false,
                reason = "",
                remaining_findings = {},
                run_outcome = "nothing",
                run_outcome_reason = "not_a_ruling"
            }
        end

        local newest_author = newest_version_author(input.story)
        if newest_author == input.author_label or newest_author == FINISHER_LABEL then
            return {
                version = located.versionId,
                hold = false,
                reason = "",
                remaining_findings = {},
                run_outcome = "nothing",
                run_outcome_reason = "already_copy_edited"
            }
        end

        local edited = work_until_done_then_report(ruling_copy_editor, string.format([[
Copy-edit story %s. Its newest version is %s: read that version and check it.
Record any revision with author label: %s.
Report the final version id (empty if you saved nothing), every finding that remains, and separately every
finding that could only be fixed by changing a legal fact (changed_fact_findings, and their number as changed_fact_count).
]], input.story, located.versionId, input.author_label))

        if (tonumber(edited.output.changed_fact_count) or 0) > 0 then
            error("A fix would change a legal fact, so a person decides. Story " .. input.story .. ", version "
                .. (edited.output.version ~= "" and edited.output.version or located.versionId) .. ". Findings left: "
                .. json.encode(edited.output.changed_fact_findings))
        end

        local final_version = find_story({story = input.story}).versionId
        local checked = Tool.get("papyrus_check_story_version")({version = final_version, wait_seconds = CHECK_WAIT_SECONDS})
        if checked.status ~= "checked" then
            error("The editorial check of version " .. final_version .. " did not finish (" .. tostring(checked.status)
                .. "), so the Copy-edit step stays open. Story " .. input.story .. ".")
        end
        local errors = error_findings(checked)
        if #errors > 0 then
            error("The copy edit left " .. #errors .. " error findings in version " .. final_version .. ", so the Copy-edit step stays open. Story "
                .. input.story .. ". Findings: " .. json.encode(errors))
        end
        Tool.get("papyrus_complete_story_step")({
            story = input.story,
            step = "copy_edit",
            note = "Copy-edited. The editorial check of version " .. final_version .. " has no error; findings left for the editor: "
                .. tostring(checked.violations) .. " violations and " .. tostring(checked.reviews) .. " for review.",
            author_label = input.author_label
        })
        return {
            version = final_version,
            hold = false,
            reason = "",
            remaining_findings = edited.output.remaining_findings
        }
    end
}
