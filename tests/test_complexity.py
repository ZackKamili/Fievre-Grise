import unittest

from backend.agents.complexity import ComplexityRouter
from backend.agents.decisions import Action, Context


class ComplexityRouterTests(unittest.TestCase):
    def setUp(self):
        self.router = ComplexityRouter()

    def test_empty_context_uses_fast_route(self):
        context = Context("a", 8, 8, 8, "parent", "domicile", False, False, "maintenir")
        result = self.router.assess(context, (Action.FOLLOW_ROUTINE, Action.STAY_HOME))
        self.assertEqual(result.route, "fast")
        self.assertEqual(result.score, 0)
        self.assertFalse(result.requires_deliberation)

    def test_received_messages_and_context_signals_use_deliberative_route(self):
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
            facts=(
                "Message de voisin_1 à 7 h : « le puits est contaminé »",
                "Ma dernière décision (6 h) : maintenir.",
            ),
            memories=("m1", "m2", "m3"),
            choices=(
                ("croyance", ("inconnue", "puits")),
                ("prevenir", ("personne", "a", "b", "c", "d")),
                ("aller", ("nulle_part", "puits", "marche", "dispensaire", "maison")),
            ),
        )
        result = self.router.assess(
            context,
            (
                Action.FOLLOW_ROUTINE,
                Action.REDUCE_CONTACTS,
                Action.STAY_HOME,
                Action.SEEK_CARE,
                Action.GET_TESTED,
                Action.HELP_NEIGHBOR,
            ),
        )
        self.assertTrue(result.requires_deliberation)
        self.assertGreaterEqual(result.score, result.threshold)
        self.assertIn("message_recu", result.signals)

    def test_routing_is_deterministic(self):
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
            facts=("Message de voisin à 7 h : « attention »",),
        )
        actions = (Action.FOLLOW_ROUTINE, Action.STAY_HOME)
        self.assertEqual(
            self.router.assess(context, actions),
            self.router.assess(context, actions),
        )

    def test_invalid_threshold_is_rejected(self):
        with self.assertRaises(ValueError):
            ComplexityRouter(0)


if __name__ == "__main__":
    unittest.main()
