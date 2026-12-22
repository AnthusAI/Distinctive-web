-- papyrus-procedure-kind: distinctive.ttab.ruling-analysis
-- Distinctive Mark: TTAB ruling analysis.
--
-- From a Board decision on TTABVUE to a draft ruling page at the reporting stage.
-- The analyst follows the ttab-ruling-analysis skill (.claude/skills/ttab-ruling-analysis/SKILL.md),
-- the same document Claude Code uses, and fetches the editorial rules from the newsroom at run time.
-- The fact-check and copy-edit stage bots take the story from there.
-- The Board files one consolidated opinion under every proceeding it decides, and the monitor delivers each copy as its own Reference. So before
-- any drafting, this run reads the opinion's first page and looks for a story of the same decision at the address its caption gives. When there
-- is one, the new copy is linked to it and nothing is drafted. A story that may or may not be the same decision ends the run failed, so Today
-- lists it for a person.
-- Run from the repository root so the skill path resolves.

Toolset "papyrus_fetch_pdf_text" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

Toolset "papyrus_find_story" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

Toolset "papyrus_stories_citing_source" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

Toolset "papyrus_link_story_reference" {
    type = "plugin",
    modules = {"papyrus_newsroom.tactus_tools"}
}

local done = require("tactus.tools.done")
local json = require("tactus.io.json")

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
address with papyrus_set_story_slug, exactly as the run gives it. Record the real steps in order: papyrus_open_story_assignment (the direction),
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

decision_identifier = Agent {
    provider = "openai",
    model = "gpt-6-luna",
    system_prompt = [[
You read the first page of a Trademark Trial and Appeal Board opinion and report what its caption says. Use only that page.
caption_address is the caption as a web address: lowercase words joined by single hyphens, with no proceeding numbers, for example
in-re-wemby-corporation or cielo-e-terra-v-hoteles-y-vinedos-del-valle-de-guadalupe.
proceeding_numbers is every serial, opposition or cancellation number in the caption, eight digits each: a consolidated decision has several.
Leave out numbers that appear only in the text or the footnotes. decision_date is the date the opinion was mailed, as YYYY-MM-DD.
]],
    tools = {},
    output = {
        caption_address = field.string{required = true},
        proceeding_numbers = field.array{required = true},
        decision_date = field.string{required = true}
    }
}

local MAXIMUM_WORK_TURNS = 12
local MAXIMUM_REPORT_ATTEMPTS = 3

local function identify_decision(first_page_text)
    local message = "Report the caption of this opinion.\n\n" .. first_page_text
    local report = decision_identifier{message = message}
    local attempts = 1
    while report.output == nil and attempts < MAXIMUM_REPORT_ATTEMPTS do
        report = decision_identifier{message = "Your last reply had no structured output. Reply with every declared output field now."}
        attempts = attempts + 1
    end
    if report.output == nil then
        error("the caption of the opinion could not be read after " .. attempts .. " attempts")
    end
    return report
end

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

local function as_lua_table(value)
    return json.decode(json.encode(value))
end

local function first_page_of(opinion_url)
    local opinion = as_lua_table(Tool.get("papyrus_fetch_pdf_text")({url = opinion_url, first_page = 1, last_page = 1}))
    return opinion.pages[1].text
end

local function eight_digit_numbers(text)
    local numbers = {}
    for digits in string.gmatch(text, "%d+") do
        if #digits == 8 then
            table.insert(numbers, digits)
        end
    end
    return numbers
end

local function decision_from(report)
    local decision = as_lua_table(report.output)
    local numbers = eight_digit_numbers(table.concat(decision.proceeding_numbers, " "))
    if #numbers == 0 then
        error("no proceeding number was found in the caption of the opinion, so it cannot be compared with the stories on the board")
    end
    return {address = decision.caption_address, numbers = numbers, date = decision.decision_date}
end

local function shares_a_number(numbers, other_numbers)
    for _, number in ipairs(numbers) do
        for _, other_number in ipairs(other_numbers) do
            if number == other_number then
                return true
            end
        end
    end
    return false
end

local function covers_the_decision(story, decision)
    local front_matter = as_lua_table(json.decode(story.frontMatterJson))
    local story_numbers = eight_digit_numbers(tostring(front_matter.proceedingNumber or "") .. " " .. tostring(front_matter.opinionUrl or ""))
    if #story_numbers == 0 then
        error("Story " .. story.lineageId .. " has the address of this decision's caption (" .. story.slug
            .. ") but records no proceeding number, so a person decides whether it is the same decision. Nothing was drafted.")
    end
    local story_date = front_matter.decisionDate or front_matter.date
    return shares_a_number(story_numbers, decision.numbers) and (story_date == nil or string.sub(tostring(story_date), 1, 10) == decision.date)
end

-- Two different decisions can share a caption (one applicant, two appeals). The second takes the caption address with its first proceeding number.
local function story_or_free_address(decision)
    local find_story = Tool.get("papyrus_find_story")
    local numbered_address = decision.address .. "-" .. decision.numbers[1]
    for _, address in ipairs({decision.address, numbered_address}) do
        local story = find_story({story = address})
        if not story.found then
            return nil, address
        end
        if covers_the_decision(story, decision) then
            return story, address
        end
    end
    error("Other decisions already hold the addresses " .. decision.address .. " and " .. numbered_address .. ". Nothing was drafted.")
end

local function has_a_story(reference)
    return reference ~= "" and #as_lua_table(Tool.get("papyrus_stories_citing_source")({reference = reference})) > 0
end

local EDITABLE_STAGES = {idea = true, reporting = true, review = true}

local function hand_the_copy_to(story, input)
    local outcome = {run_outcome = "nothing", run_outcome_reason = "decision_already_has_a_story"}
    if input.reference ~= "" and EDITABLE_STAGES[story.stage] then
        Tool.get("papyrus_link_story_reference")({
            story = story.lineageId,
            reference = input.reference,
            role = "based_on",
            note = "Another copy of the same consolidated opinion, filed under " .. input.proceeding .. ".",
            author_label = input.author_label
        })
        outcome = {}
    end
    return {
        story = story.lineageId,
        version_id = story.versionId,
        title = tostring(as_lua_table(json.decode(story.frontMatterJson)).title or ""),
        precedent_or_pattern = "",
        suggested_stars = 0,
        stars_reason = "",
        uncertain_points = {},
        next_step = "This decision already has a story, so nothing was drafted.",
        run_outcome = outcome.run_outcome,
        run_outcome_reason = outcome.run_outcome_reason
    }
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
        next_step = field.string{required = true},
        run_outcome = field.string{description = "nothing when the decision already has a story and the copy was not linked to it; the runner records it"},
        run_outcome_reason = field.string{description = "decision_already_has_a_story"}
    },
    function(input)
        local address = "from the caption"
        if input.story == "" and not has_a_story(input.reference) then
            local story_of_the_decision, free_address = story_or_free_address(decision_from(identify_decision(first_page_of(input.opinion_url))))
            if story_of_the_decision ~= nil then
                return hand_the_copy_to(story_of_the_decision, input)
            end
            address = free_address
        end

        local draft = work_until_done_then_report(ruling_analyst, string.format([[
Analyze this TTAB decision for Distinctive Mark.

Proceeding: %s
Opinion PDF: %s
Monitor's Reference for the opinion: %s
Existing story on the board: %s
Address for a new story: %s
Record saved versions with author label: %s
Register the opinion as a reference in corpus: %s

Follow the skill. In the front matter, proceedingNumber names every proceeding in the opinion's caption, and decisionDate is always filled in. Create the story in the rulings section at stage reporting (pass stage "reporting" explicitly to papyrus_create_story) if none is given, save the draft version, then call done.
Return the story lineage, the saved version id, the title, the precedent statement (or the pattern, for a
non-precedential decision), the stars you suggested with your one-line reason, and every point you were unsure how to state.
]], input.proceeding, input.opinion_url, input.reference ~= "" and input.reference or "none (register the opinion)", input.story ~= "" and input.story or "none", address, input.author_label, input.corpus))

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
