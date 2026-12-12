-- papyrus-procedure-kind: distinctive.ruling.finish
-- Distinctive Mark: ruling finish stage bot.
--
-- Runs when a ruling story enters the typesetting stage (after the fact check and the copy edit). Follows the ruling-finish skill
-- (.claude/skills/ruling-finish/SKILL.md): Concepts, related content, and the reviews for AI readers, search and social previews, each recorded
-- on the checklist by this agent. It never closes the review of readers, never rates, never moves the stage and never publishes.
-- Run from the repository root so the skill path resolves.

local done = require("tactus.tools.done")

Toolset "papyrus" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

ruling_finisher = Agent {
    provider = "openai",
    model = "gpt-6-luna",
    system_prompt = [[
You are Distinctive Mark's ruling finisher. Follow the ruling-finish skill step by step. Use the papyrus tools for everything:
papyrus_find_story and papyrus_editorial_context to read, papyrus_search_concepts, papyrus_related_concepts and papyrus_link_concepts for
Concepts, papyrus_suggest_links and papyrus_link_stories for related content, papyrus_check_story_lenses for the reviews, and
papyrus_complete_story_step to close each step you did, with its findings. Never close the review of readers, never rate, never change
the text or the stage, never publish. When finished, call done.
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
        story = field.string{required = true, description = "Story lineage id"},
        version = field.string{required = true, description = "Id of the version that entered the stage"},
        versionNumber = field.number{default = 0},
        stage = field.string{default = ""},
        runKey = field.string{default = ""},
        automationId = field.string{default = ""},
        hop = field.number{default = 0},
        author_label = field.string{default = "Ruling finisher (Tactus)", description = "Name recorded on the steps it closes"}
    },
    output = {
        version = field.string{required = true},
        hold = field.boolean{required = true},
        reason = field.string{required = true},
        closed = field.array{required = true},
        left_open = field.array{required = true}
    },
    function(input)
        local finished = work_until_done_then_report(ruling_finisher, string.format([[
Finish the checklist steps you can for story %s (version %s). Record each step you close with author label: %s.
Report each step you closed with its note, and each step you left open and why.
]], input.story, input.version, input.author_label))

        return {
            version = input.version,
            hold = false,
            reason = "",
            closed = finished.output.closed,
            left_open = finished.output.left_open
        }
    end
}
