"""Pipeline tests with a scripted model so they run offline and deterministically."""
import pytest

from app.agents.pipeline import Deps, run_incident
from app.engine import risk
from app.engine.world import World
from app.llm.providers import Completion


class ScriptedLLM:
    """Returns a canned answer per agent, keyed on a phrase from its system prompt."""

    def __init__(self, answers: dict[str, dict]):
        self.answers = answers

    async def complete(self, system, prompt, schema=None):
        for key, data in self.answers.items():
            if key in system:
                return Completion(data, "test", "scripted", 1), []
        return None, ["no script"]


class NoLLM:
    async def complete(self, system, prompt, schema=None):
        return None, ["offline"]


async def _noop(kind, payload):
    pass


def _incident(level="Red", hazard="flood", district="EKM"):
    a = risk.Assessment(hazard, level, 0.5, "test reading")
    return {"id": "KL-TEST-1", "district": district, "assessment": a.to_dict(), "level": level,
            "source": "sensor", "sensor": {"station": "Aluva (Periyar)"}}


@pytest.mark.asyncio
async def test_rules_only_red_flood_dispatches_everything():
    w = World()
    out = await run_incident(_incident(), Deps(w, NoLLM(), _noop))
    assert out["status"] == "dispatched"
    assert len(out["plan"]["ambulances"]) == 2
    assert len(out["plan"]["rescue_units"]) == 2
    assert sum(s["people"] for s in out["plan"]["shelters"]) == out["plan"]["evacuees"]
    assert [s["agent"] for s in out["trace"]] == [
        "Hazard analyst", "Logistics planner", "Medical officer", "Incident commander"]
    assert all(s["provider"] == "rules" for s in out["trace"])


@pytest.mark.asyncio
async def test_yellow_alert_skips_dispatch_agents():
    out = await run_incident(_incident(level="Yellow"), Deps(World(), NoLLM(), _noop))
    assert out["status"] == "monitoring"
    assert [s["agent"] for s in out["trace"]] == ["Hazard analyst", "Incident commander"]


@pytest.mark.asyncio
async def test_guardrails_correct_bad_model_output():
    llm = ScriptedLLM({
        "hazard analyst": {"level": "Green", "summary": "fine", "road_closures": ["TVM-KLM"], "evacuees": 99999},
        "logistics planner": {"shelters": [{"id": "SH-FAKE", "people": 50}], "rescue_units": ["BOAT-ZZZ"],
                              "reasoning": "x"},
        "medical dispatch": {"ambulances": ["AMB-EKM-02", "AMB-EKM-02", "AMB-NOPE"], "reasoning": "y"},
        "incident commander": {"order": "Go."},
    })
    out = await run_incident(_incident(), Deps(World(), llm, _noop))
    hazard, logistics, medical, _ = out["trace"]
    # Model tried to downgrade a Red reading: kept at Red.
    assert out["level"] == "Red"
    assert any("Kept Red" in n for n in hazard["notes"])
    # Closure for a road nowhere near Ernakulam is ignored.
    assert out["plan"]["road_closures"] == []
    # Evacuee estimate is clamped into the modelled range.
    assert out["plan"]["evacuees"] < 99999
    # Unknown units are rejected and replaced with real ones.
    assert all(u["id"].startswith("BOAT-") and u["id"] != "BOAT-ZZZ" for u in out["plan"]["rescue_units"])
    ids = [u["id"] for u in out["plan"]["ambulances"]]
    assert len(ids) == 2 and len(set(ids)) == 2 and "AMB-NOPE" not in ids
    assert any(u["grade"] == "ALS" for u in out["plan"]["ambulances"])
    assert any("SH-FAKE" in n for n in logistics["notes"])
    assert medical["provider"] == "test"


@pytest.mark.asyncio
async def test_concurrent_incidents_do_not_double_book():
    import asyncio
    w = World()
    deps = Deps(w, NoLLM(), _noop)
    a, b = _incident(), {**_incident(), "id": "KL-TEST-2"}
    r1, r2 = await asyncio.gather(run_incident(a, deps), run_incident(b, deps))
    ids1 = {u["id"] for u in r1["plan"]["ambulances"]}
    ids2 = {u["id"] for u in r2["plan"]["ambulances"]}
    assert ids1 and ids2 and not (ids1 & ids2)
