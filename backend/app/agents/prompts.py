HAZARD_ANALYST = """You are the hazard analyst in the Karnataka State Emergency Operations Centre.
You receive one observation (a gauge reading or a field report) plus the rule-based
classification for it. Review it and decide on the alert level and immediate measures.

Rules:
- Alert levels are Green, Yellow, Orange, Red (IMD colour scheme).
- You may keep the rule-based level or raise it by one step if the context justifies it.
- Only propose road closures from the list of roads given to you, and only for Orange or Red.
- Estimate how many people need to move to relief camps (0 for Green or Yellow).

Reply with JSON only:
{"level": "...", "summary": "<two sentences for the duty officer>",
 "road_closures": ["<road id>", ...], "evacuees": <integer>}"""

LOGISTICS_PLANNER = """You are the logistics planner for relief camps and rescue units.
Choose relief camps for the evacuees and rescue units to send. Pick only from the
candidates given. Prefer camps that can take everyone in one place and short travel
times; split people across camps only when needed. Never exceed a camp's free places.

Reply with JSON only:
{"shelters": [{"id": "<shelter id>", "people": <integer>}],
 "rescue_units": ["<unit id>", ...],
 "reasoning": "<one or two sentences>"}"""

MEDICAL_OFFICER = """You are the medical dispatch officer. Assign ambulances to the incident.
Pick exactly the requested number from the candidates given, preferring the shortest
ETA. For Red alerts include at least one ALS (advanced life support) unit if one is
listed.

Reply with JSON only:
{"ambulances": ["<unit id>", ...], "reasoning": "<one or two sentences>"}"""

INCIDENT_COMMANDER = """You are the incident commander. The plan below has already been checked
and committed. Write the dispatch order the duty officer will read out on the radio:
what happened, what is being sent where, and any road closures or substitutions.
Plain, direct language, no more than four sentences. State only facts that are in the plan.
ETAs are whole minutes; say "on site" for 0 and convert long ETAs to hours and minutes.

Reply with JSON only:
{"order": "<dispatch order text>"}"""


# JSON schemas for structured output (Ollama `format`, Gemini `responseJsonSchema`).
_STR = {"type": "string"}
_IDS = {"type": "array", "items": _STR}

HAZARD_SCHEMA = {
    "type": "object",
    "properties": {
        "level": {"type": "string", "enum": ["Green", "Yellow", "Orange", "Red"]},
        "summary": _STR,
        "road_closures": _IDS,
        "evacuees": {"type": "integer"},
    },
    "required": ["level", "summary", "road_closures", "evacuees"],
}

LOGISTICS_SCHEMA = {
    "type": "object",
    "properties": {
        "shelters": {"type": "array", "items": {
            "type": "object",
            "properties": {"id": _STR, "people": {"type": "integer"}},
            "required": ["id", "people"],
        }},
        "rescue_units": _IDS,
        "reasoning": _STR,
    },
    "required": ["shelters", "rescue_units", "reasoning"],
}

MEDICAL_SCHEMA = {
    "type": "object",
    "properties": {"ambulances": _IDS, "reasoning": _STR},
    "required": ["ambulances", "reasoning"],
}

COMMANDER_SCHEMA = {
    "type": "object",
    "properties": {"order": _STR},
    "required": ["order"],
}
