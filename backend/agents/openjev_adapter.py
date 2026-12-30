import asyncio
import json
from math import isclose, isfinite
from time import perf_counter
from urllib.request import ProxyHandler, Request, build_opener

from .decisions import Action, Proposal, observed_context

LABELS = {
    Action.FOLLOW_ROUTINE: "Suivre sa routine",
    Action.REDUCE_CONTACTS: "Réduire ses contacts",
    Action.STAY_HOME: "Rester au domicile",
    Action.SEEK_CARE: "Aller au dispensaire",
    Action.OPEN_SHOP: "Ouvrir la boutique",
    Action.CLOSE_SHOP: "Fermer la boutique",
    Action.NO_OP: "Conserver l'état",
    Action.GO_HOME: "Rentrer chez soi maintenant",
    Action.KEEP_DISTANCE: "Garder ses distances",
    Action.GET_TESTED: "Se faire tester",
    Action.BUY_MASK: "Acheter un masque",
    Action.HELP_NEIGHBOR: "Aider un voisin vulnérable",
    Action.GO_SHOPPING: "Faire des courses",
}
LIMIT = 4096


def fit(body):
    """Garde la requête sous la limite locale : souvenirs, puis messages reçus,
    puis longueur des faits sont réduits en premier ; le raisonnement rédigé
    (« Mon raisonnement », « Cause que je crois vraie ») est gardé."""

    def size():
        return len(json.dumps(body, ensure_ascii=False).encode())

    state = body["state"]
    while size() > LIMIT and state.get("memories"):
        state["memories"] = list(state["memories"])[:-1]
    facts = list(state.get("facts", ()))
    while size() > LIMIT and any(f.startswith("Message de") for f in facts):
        facts.remove(next(f for f in facts if f.startswith("Message de")))
        state["facts"] = facts
    if size() > LIMIT:
        state["facts"] = [f[:160] for f in facts]
    return json.dumps(body, ensure_ascii=False).encode()


def decode(payload, allowed):
    answer = payload["answers"]["action"]
    scores = answer["probabilities"]
    if answer.get("type") != "choice" or set(scores) != set(allowed):
        raise ValueError("Candidats OpenJEV incompatibles")
    if any(
        type(v) not in (float, int) or not isfinite(v) or not 0 <= v <= 1
        for v in scores.values()
    ):
        raise ValueError("Scores OpenJEV invalides")
    if not isclose(sum(scores.values()), 1, abs_tol=1e-6):
        raise ValueError("Somme des scores OpenJEV invalide")
    choice = min(scores, key=lambda key: (-scores[key], key))
    if answer["choice"] not in scores or scores[answer["choice"]] != scores[choice]:
        raise ValueError("Choix OpenJEV hors maximum")
    return Proposal(
        Action(choice),
        "Maximum du score OpenJEV",
        {
            "scores": scores,
            "selection": "argmax_lexical",
            "usage": payload.get("usage"),
        },
    )


def decode_proposals(payload, proposals):
    """Valide le classement OpenJEV et retourne l'indice de la proposition retenue."""
    answer = payload["answers"]["proposal"]
    identifiers = [f"P{index}" for index in range(1, len(proposals) + 1)]
    scores = answer["probabilities"]
    if answer.get("type") != "choice" or set(scores) != set(identifiers):
        raise ValueError("Candidats de propositions OpenJEV incompatibles")
    if any(
        type(value) not in (float, int) or not isfinite(value) or not 0 <= value <= 1
        for value in scores.values()
    ):
        raise ValueError("Scores de propositions OpenJEV invalides")
    if not isclose(sum(scores.values()), 1, abs_tol=1e-6):
        raise ValueError("Somme des scores de propositions invalide")
    winner = min(scores, key=lambda key: (-scores[key], key))
    selected_id = answer.get("choice")
    if selected_id != winner:
        raise ValueError("Choix OpenJEV hors maximum")
    return proposals[identifiers.index(selected_id)], {
        "scores": scores,
        "proposal_scores": scores,
        "selection": "argmax_lexical",
        "selected_proposal_id": selected_id,
        "usage": payload.get("usage"),
    }


class OpenJEV:
    def __init__(self, model: str, port: int = 8791):
        self.model = model
        self.url = f"http://127.0.0.1:{port}/v1/systemone"
        self.lock = None

    async def rank_proposals(self, context, allowed_actions, proposals):
        """Fait arbitrer par OpenJEV trois propositions déjà validées par le LLM."""
        if len(proposals) != 3:
            raise ValueError("OpenJEV attend exactement trois propositions")
        criteria = {}
        for index, proposal in enumerate(proposals, start=1):
            if proposal.action not in allowed_actions:
                raise ValueError(f"Proposition P{index} contient une action interdite")
            choices = (proposal.evidence or {}).get("choix", {})
            description = {
                "action": str(proposal.action),
                "action_description": LABELS.get(proposal.action, str(proposal.action)),
                "raison": str(proposal.reason)[:160],
                "choix": choices,
            }
            criteria[f"P{index}"] = json.dumps(description, ensure_ascii=False)

        body = {
            "model": self.model,
            "state": observed_context(context),
            "questions": {
                "proposal": {
                    "type": "choice",
                    "criteria": criteria,
                    "instructions": (
                        "Choisis la proposition la plus cohérente avec l'état réel, "
                        "les faits observés, les souvenirs et les contraintes de cet "
                        "habitant fictif. N'ajoute aucun fait. Compare les propositions "
                        "sur leur cohérence et leur faisabilité."
                    ),
                }
            },
        }
        raw = fit(body)
        if len(raw) > LIMIT:
            raise ValueError("Contexte de classement OpenJEV hors limite locale")

        def run():
            start = perf_counter()
            with build_opener(ProxyHandler({})).open(
                Request(self.url, raw, {"Content-Type": "application/json"}),
                timeout=25,
            ) as response:
                payload = json.load(response)
            selected, ranking = decode_proposals(payload, proposals)
            ranking["latency_ms"] = (perf_counter() - start) * 1000
            evidence = dict(selected.evidence or {})
            evidence.update(ranking)
            return Proposal(selected.action, selected.reason, evidence)

        if self.lock is None:
            self.lock = asyncio.Lock()
        async with self.lock:
            return await asyncio.wait_for(asyncio.to_thread(run), 25)

    async def decide(self, context, allowed_actions):
        candidates = {action: LABELS[action] for action in allowed_actions}
        body = {
            "model": self.model,
            "state": observed_context(context),
            "questions": {
                "action": {
                    "type": "choice",
                    "criteria": candidates,
                    "instructions": "Choisis l'action la plus cohérente pour cet habitant fictif.",
                }
            },
        }
        prompts = {
            "croyance": "Quelle cause cet habitant croit-il vraie, d'après ce qu'il a reçu ?",
            "prevenir": "Qui cet habitant prévient-il de ce qu'il croit ?",
            "aller": "Où cet habitant va-t-il ensuite ?",
        }
        for name, values in context.choices:
            body["questions"][name] = {
                "type": "choice",
                "criteria": {value: value.replace("_", " ") for value in values},
                "instructions": prompts.get(name, name),
            }
        raw = fit(body)
        if len(raw) > LIMIT:
            raise ValueError("Contexte OpenJEV hors limite locale")

        def run():
            start = perf_counter()
            with build_opener(ProxyHandler({})).open(
                Request(self.url, raw, {"Content-Type": "application/json"}), timeout=25
            ) as response:
                payload = json.load(response)
                result = decode(payload, candidates)
                choices = {}
                for name, values in context.choices:
                    answer = payload["answers"][name]
                    scores = answer["probabilities"]
                    if set(scores) != set(values):
                        raise ValueError("Candidats OpenJEV incompatibles : " + name)
                    choices[name] = min(scores, key=lambda key: (-scores[key], key))
                if choices:
                    result.evidence["choix"] = choices
            result.evidence["latency_ms"] = (perf_counter() - start) * 1000
            return result

        # Un seul serveur OpenJEV sert tous les modèles du panel : un appel à la fois.
        if self.lock is None:
            self.lock = asyncio.Lock()
        async with self.lock:
            return await asyncio.wait_for(asyncio.to_thread(run), 25)
