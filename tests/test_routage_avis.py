import tempfile
import unittest
from pathlib import Path

from backend.agents.complexity import ComplexityRouter
from backend.agents.decisions import current_actions
from backend.api.app import decision_context
from backend.api.session import Live
from backend.config import load_run
from backend.simulation.baseline import Baseline
from backend.simulation.world import Scenario


class AvisRecus(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.sim = Baseline(
            Scenario(
                load_run(Path("configs/runs/baseline.yaml")),
                Path("configs/scenarios/corvale_map.yaml"),
            )
        )
        self.live = Live(self.sim, None, Path(folder.name) / "test.sqlite3")
        self.addCleanup(self.live.repo.close)
        self.agent = "parent_quartier_bas_01"
        self.peer = "commercant_quartier_bas_01"
        self.live.assigned[self.agent] = "openjev+gemma3-1b"

    def assess(self, tick):
        self.sim.clock.tick = tick
        ctx = decision_context(self.live, self.agent, autonomy=True)
        return ComplexityRouter().assess(ctx, current_actions(ctx))

    def tell(self, claim, tick, text=None):
        self.sim.clock.tick = tick
        self.live.observe(self.sim.warn(self.peer, self.agent, claim, tick, text), [])

    def test_bulletin_par_defaut_visible_apres_reception(self):
        self.assertEqual(self.assess(80).route, "fast")
        self.sim.clock.tick = 81
        self.live.observe(self.sim.communications(4, 9 * 60), [])
        self.assertFalse(self.live.received_messages(self.agent, 80))
        self.assertIn("message_recu", self.assess(88).signals)
        self.assertIn(
            "contacts rapprochés", self.live.received_messages(self.agent, 88)[0]
        )
        self.assertFalse(self.live.received_messages(self.agent, 106))

    def test_destinataire_et_limite_temporelle(self):
        self.tell("puits", 8)
        self.assertFalse(self.live.received_messages(self.peer, 8))
        self.live.decisions[self.agent] = {"tick": 8, "action": "maintenir"}
        self.assertTrue(self.live.received_messages(self.agent, 16))
        self.live.decisions[self.agent]["tick"] = 16
        self.assertFalse(self.live.received_messages(self.agent, 32))

    def test_texte_prioritaire_sans_doublon(self):
        self.tell("puits", 7, "Je soupçonne le puits.")
        messages = self.live.received_messages(self.agent, 8)
        self.assertEqual(len(messages), 1)
        self.assertIn("« Je soupçonne le puits. »", messages[0])
        self.assertNotIn("messages_multiples", self.assess(8).signals)

    def test_conflit_de_causes_en_francais(self):
        self.tell("puits", 6)
        self.tell("contact_rapproche", 7, "Prudence avec les CONTACTS RAPPROCHÉS.")
        result = self.assess(8)
        self.assertIn("informations_contradictoires", result.signals)
        self.assertEqual(result.route, "deliberative")

    def test_aucune_cause_inventee(self):
        self.tell(None, 7)
        self.assertFalse(self.live.received_messages(self.agent, 8))
        self.assertNotIn("message_recu", self.assess(8).signals)

    def test_les_trois_derniers_messages_visibles(self):
        for tick in (1, 2, 3, 4, 14):
            self.tell(None, tick, f"Information {tick}.")
        messages = self.live.received_messages(self.agent, 8)
        self.assertEqual(len(messages), 3)
        self.assertIn("Information 2.", messages[0])
        self.assertIn("Information 4.", messages[-1])
