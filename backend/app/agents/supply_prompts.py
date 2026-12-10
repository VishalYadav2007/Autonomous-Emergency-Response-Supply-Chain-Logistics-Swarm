"""Prompts and JSON schemas for the 5-agent emergency supply-chain swarm."""

HAZARD_WEATHER_PROMPT = """You are the Hazard & Weather Agent for Karnataka Disaster Response.
Review active blocked corridors, recent weather/river alerts, and the target district.
Flag any risky corridors or weather hazards that affect supply convoys.

Reply with JSON only:
{"risk_level": "low|moderate|high|critical", "unsafe_roads": ["<road id>"], "advisory": "<1-2 concise sentences>"}"""

INVENTORY_SUPPLIER_PROMPT = """You are the Inventory & Supplier Agent for Karnataka regional warehouses.
Select warehouse allocations from the candidates given to fulfill the requested relief quantity.
Never exceed a warehouse's available stock. Split across multiple warehouses only if needed.

Reply with JSON only:
{"allocations": [{"warehouse_id": "<id>", "quantity": <int>}], "reasoning": "<1-2 concise sentences>"}"""

ROUTING_FLEET_PROMPT = """You are the Routing & Fleet Agent for Karnataka supply logistics.
Review the proposed warehouse allocations, available fleet vehicles, and safe routes avoiding blocked roads.
Confirm vehicle-to-warehouse assignments preferring shortest safe travel time and matching vehicle type.

Reply with JSON only:
{"assignments": [{"warehouse_id": "<id>", "vehicle_id": "<id>"}], "reasoning": "<1-2 concise sentences>"}"""

DISPATCH_COORDINATOR_PROMPT = """You are the Dispatch & Coordinator Agent (Supervisor) for Karnataka emergency supply chains.
Summarize the autonomous dispatch plan, stock reservations, assigned fleet vehicles, and any fallback/conflict resolutions.
Keep it concise, factual, and under 3 sentences.

Reply with JSON only:
{"dispatch_note": "<concise dispatch summary>"}"""

_STR = {"type": "string"}
_IDS = {"type": "array", "items": _STR}

HAZARD_WEATHER_SCHEMA = {
    "type": "object",
    "properties": {
        "risk_level": {"type": "string", "enum": ["low", "moderate", "high", "critical"]},
        "unsafe_roads": _IDS,
        "advisory": _STR,
    },
    "required": ["risk_level", "unsafe_roads", "advisory"],
}

INVENTORY_SCHEMA = {
    "type": "object",
    "properties": {
        "allocations": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"warehouse_id": _STR, "quantity": {"type": "integer"}},
                "required": ["warehouse_id", "quantity"],
            },
        },
        "reasoning": _STR,
    },
    "required": ["allocations", "reasoning"],
}

ROUTING_FLEET_SCHEMA = {
    "type": "object",
    "properties": {
        "assignments": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"warehouse_id": _STR, "vehicle_id": _STR},
                "required": ["warehouse_id", "vehicle_id"],
            },
        },
        "reasoning": _STR,
    },
    "required": ["assignments", "reasoning"],
}

COORDINATOR_SCHEMA = {
    "type": "object",
    "properties": {"dispatch_note": _STR},
    "required": ["dispatch_note"],
}
