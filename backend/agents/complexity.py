"""Routage déterministe de la complexité des décisions.

Ce module ne fait aucun appel réseau ou modèle : il utilise uniquement les
signaux déjà présents dans le contexte de simulation. Le seuil et les signaux
sont conservés dans les preuves afin que le routage soit explicable.
"""

import re
from dataclasses import dataclass

from .language import normalize


@dataclass(frozen=True)
class ComplexityAssessment:
    route: str
    score: int
    threshold: int
    signals: tuple[str, ...]

    @property
    def requires_deliberation(self) -> bool:
        return self.route == "deliberative"

    def as_dict(self) -> dict:
        return {
            "route": self.route,
            "score": self.score,
            "threshold": self.threshold,
            "signals": list(self.signals),
        }


class ComplexityRouter:
    """Classe une situation sans LLM, de façon déterministe et auditable.

    Le seuil par défaut est volontairement prudent : une décision ne passe dans
    la voie LLM que lorsque plusieurs indices de contexte ou un événement social
    significatif sont présents.
    """

    def __init__(self, threshold: int = 6):
        if threshold < 1:
            raise ValueError("Le seuil de complexité doit être positif")
        self.threshold = threshold

    def assess(self, context, allowed_actions) -> ComplexityAssessment:
        allowed_actions = tuple(allowed_actions)
        score = 0
        signals = []
        facts = tuple(str(item) for item in context.facts)
        messages = [fact for fact in facts if fact.casefold().startswith("message de ")]

        def add(points: int, name: str):
            nonlocal score
            score += points
            signals.append(name)

        if messages:
            add(3, "message_recu")
        if len(messages) >= 2:
            add(1, "messages_multiples")

        claims = set()
        for message in messages:
            # Exclure le nom de la source du contenu analysé.
            body = normalize(message.split(" h : ", 1)[-1]).replace("_", " ")
            if re.search(r"\bpuits\b", body):
                claims.add("puits")
            if re.search(r"\bcontacts?\s+rapproches?\b", body):
                claims.add("contact_rapproche")
        if len(claims) > 1:
            add(2, "informations_contradictoires")

        if any("ma dernière décision" in fact.casefold() for fact in facts):
            add(1, "decision_precedente")
        if any(
            fact.casefold().startswith(("mon dernier test", "je porte un masque"))
            for fact in facts
        ):
            add(1, "etat_sanitaire_etendu")
        if len(context.memories) >= 3:
            add(1, "plusieurs_souvenirs")

        choices = dict(context.choices)
        if len(choices.get("croyance", ())) > 1:
            add(1, "alternatives_de_croyance")
        if len(choices.get("prevenir", ())) > 4:
            add(1, "choix_social_etendu")
        if len(choices.get("aller", ())) > 4:
            add(1, "choix_de_destination_etendu")
        if len(allowed_actions) > 5:
            add(1, "ensemble_actions_etendu")

        route = "deliberative" if score >= self.threshold else "fast"
        return ComplexityAssessment(route, score, self.threshold, tuple(signals))
