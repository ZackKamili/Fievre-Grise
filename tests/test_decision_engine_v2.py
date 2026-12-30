import asyncio
import json
import unittest

from backend.agents.chat_model import ChatDecision
from backend.agents.combined import CombinedDecision
from backend.agents.decisions import Action, Context, Proposal
from backend.agents.openjev_adapter import decode_proposals
from backend.agents.providers.llamacpp import Generation


class FakeOpenJEV:
    def __init__(self):
        self.direct_calls = 0
        self.rank_calls = 0

    async def decide(self, context, allowed):
        self.direct_calls += 1
        return Proposal(Action.STAY_HOME, "OpenJEV direct", {"latency_ms": 5.0})

    async def rank_proposals(self, context, allowed, proposals):
        self.rank_calls += 1
        selected = proposals[1]
        return Proposal(
            selected.action,
            selected.reason,
            dict(selected.evidence)
            | {
                "selected_proposal_id": "P2",
                "proposal_scores": {"P1": 0.1, "P2": 0.8, "P3": 0.1},
                "latency_ms": 7.0,
            },
        )


class FakeWriter:
    model = "fake-local-model"

    def __init__(self, fail=False):
        self.calls = 0
        self.fail = fail
        self.evidence = {"latency_ms": 12.0}

    async def propose(self, context, allowed):
        self.calls += 1
        if self.fail:
            raise ValueError("synthetic writer failure")
        return [
            Proposal(
                Action.FOLLOW_ROUTINE, "Option A", {"choix": {"raison": "Option A"}}
            ),
            Proposal(
                Action.REDUCE_CONTACTS, "Option B", {"choix": {"raison": "Option B"}}
            ),
            Proposal(Action.STAY_HOME, "Option C", {"choix": {"raison": "Option C"}}),
        ]


def complex_context():
    return Context(
        "a",
        8,
        8,
        8,
        "parent",
        "domicile",
        False,
        False,
        "maintenir",
        facts=(
            "Message de voisin_1 à 7 h : « attention au puits »",
            "Ma dernière décision (6 h) : maintenir.",
        ),
        memories=("m1", "m2", "m3"),
        choices=(
            ("croyance", ("inconnue", "puits")),
            ("prevenir", ("personne", "a", "b", "c", "d")),
            ("aller", ("nulle_part", "puits", "marche", "dispensaire", "maison")),
        ),
    )


class CombinedDecisionV2Tests(unittest.TestCase):
    def test_simple_route_skips_the_llm(self):
        openjev = FakeOpenJEV()
        writer = FakeWriter()
        provider = CombinedDecision(openjev, writer)
        context = Context("a", 8, 8, 8, "parent", "domicile", False, False, "maintenir")
        result = asyncio.run(
            provider.decide(context, (Action.FOLLOW_ROUTINE, Action.STAY_HOME))
        )
        self.assertEqual(result.action, Action.STAY_HOME)
        self.assertEqual(openjev.direct_calls, 1)
        self.assertEqual(openjev.rank_calls, 0)
        self.assertEqual(writer.calls, 0)
        self.assertEqual(result.evidence["decision_route"], "fast")
        self.assertFalse(result.evidence["llm_called"])

    def test_complex_route_generates_and_ranks_three_proposals(self):
        openjev = FakeOpenJEV()
        writer = FakeWriter()
        provider = CombinedDecision(openjev, writer)
        allowed = (
            Action.FOLLOW_ROUTINE,
            Action.REDUCE_CONTACTS,
            Action.STAY_HOME,
            Action.SEEK_CARE,
            Action.GET_TESTED,
            Action.HELP_NEIGHBOR,
        )
        result = asyncio.run(provider.decide(complex_context(), allowed))
        self.assertEqual(result.action, Action.REDUCE_CONTACTS)
        self.assertEqual(writer.calls, 1)
        self.assertEqual(openjev.rank_calls, 1)
        self.assertEqual(openjev.direct_calls, 0)
        self.assertEqual(result.evidence["decision_route"], "deliberative")
        self.assertEqual(len(result.evidence["proposals"]), 3)
        self.assertEqual(result.evidence["selected_proposal_id"], "P2")

    def test_writer_failure_falls_back_to_direct_openjev(self):
        openjev = FakeOpenJEV()
        writer = FakeWriter(fail=True)
        provider = CombinedDecision(openjev, writer)
        allowed = (
            Action.FOLLOW_ROUTINE,
            Action.REDUCE_CONTACTS,
            Action.STAY_HOME,
            Action.SEEK_CARE,
            Action.GET_TESTED,
            Action.HELP_NEIGHBOR,
        )
        result = asyncio.run(provider.decide(complex_context(), allowed))
        self.assertEqual(result.action, Action.STAY_HOME)
        self.assertEqual(openjev.direct_calls, 1)
        self.assertEqual(result.evidence["decision_route"], "openjev_fallback")
        self.assertIn("synthetic writer failure", result.evidence["fallback_reason"])

    def test_openjev_proposal_scores_must_be_normalized_and_select_maximum(self):
        proposals = [
            Proposal(Action.FOLLOW_ROUTINE, "A", {}),
            Proposal(Action.REDUCE_CONTACTS, "B", {}),
            Proposal(Action.STAY_HOME, "C", {}),
        ]
        payload = {
            "answers": {
                "proposal": {
                    "type": "choice",
                    "choice": "P2",
                    "probabilities": {"P1": 0.1, "P2": 0.8, "P3": 0.1},
                }
            }
        }
        selected, evidence = decode_proposals(payload, proposals)
        self.assertEqual(selected.action, Action.REDUCE_CONTACTS)
        self.assertEqual(evidence["selected_proposal_id"], "P2")
        payload["answers"]["proposal"]["choice"] = "P1"
        with self.assertRaises(ValueError):
            decode_proposals(payload, proposals)


class FakeGenerationProvider:
    def __init__(self, text):
        self.text = text
        self.schema = None

    async def generate(self, prompt, schema, *, timeout, max_tokens):
        self.schema = schema
        return Generation(self.text, 42, 120, 18.5)


class ChatDecisionProposalTests(unittest.TestCase):
    def test_chat_model_parses_exactly_three_structured_proposals(self):
        context = Context(
            "a",
            8,
            8,
            8,
            "parent",
            "domicile",
            False,
            False,
            "maintenir",
            choices=(
                ("croyance", ("inconnue", "puits")),
                ("prevenir", ("personne", "voisin")),
                ("aller", ("nulle_part", "dispensaire")),
            ),
        )
        candidates = []
        for action, reason, belief, target, place, message in (
            (
                "FOLLOW_ROUTINE",
                "Continuer prudemment.",
                "inconnue",
                "personne",
                "nulle_part",
                "",
            ),
            (
                "REDUCE_CONTACTS",
                "Limiter les contacts.",
                "puits",
                "voisin",
                "nulle_part",
                "Fais attention au puits.",
            ),
            ("STAY_HOME", "Rester chez moi.", "inconnue", "personne", "nulle_part", ""),
        ):
            candidates.append(
                {
                    "action": action,
                    "raison": reason,
                    "croyance": belief,
                    "prevenir": target,
                    "aller": place,
                    "message": message,
                }
            )
        decision = ChatDecision("fake", 1234)
        decision._template = lambda messages, timeout: "FAKE PROMPT"
        decision.provider = FakeGenerationProvider(
            json.dumps({"proposals": candidates})
        )
        proposals = asyncio.run(
            decision.propose(
                context,
                (Action.FOLLOW_ROUTINE, Action.REDUCE_CONTACTS, Action.STAY_HOME),
            )
        )
        self.assertEqual(len(proposals), 3)
        self.assertEqual(proposals[1].action, Action.REDUCE_CONTACTS)
        self.assertEqual(proposals[1].evidence["choix"]["prevenir"], "voisin")
        self.assertEqual(
            decision.provider.schema["properties"]["proposals"]["maxItems"], 3
        )


if __name__ == "__main__":
    unittest.main()
