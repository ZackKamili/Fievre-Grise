"""Orchestration adaptative : OpenJEV direct ou arbitrage de propositions LLM."""

from dataclasses import replace
from time import perf_counter

from .complexity import ComplexityRouter
from .decisions import Proposal
from .openjev_adapter import LABELS


class CombinedDecision:
    def __init__(self, openjev, writer, router=None):
        self.openjev = openjev
        self.writer = writer
        self.router = router or ComplexityRouter()
        self.model = f"openjev+{writer.model}"
        self.evidence = {}

    async def decide(self, context, allowed_actions):
        # Compatibilité avec les fournisseurs de test/anciens adaptateurs qui
        # n'exposent pas encore propose() et rank_proposals(). Le chemin de
        # production ChatDecision + OpenJEV utilise toujours le nouveau routage.
        if not callable(getattr(self.writer, "propose", None)) or not callable(
            getattr(self.openjev, "rank_proposals", None)
        ):
            return await self._legacy_decide(context, allowed_actions)

        assessment = self.router.assess(context, allowed_actions)
        started = perf_counter()

        if not assessment.requires_deliberation:
            decision = await self.openjev.decide(context, allowed_actions)
            evidence = dict(decision.evidence or {})
            evidence.update(
                decideur="openjev",
                redacteur=self.writer.model,
                decision_route="fast",
                llm_called=False,
                complexity=assessment.as_dict(),
                latences={
                    "redaction_ms": 0.0,
                    "decision_ms": evidence.get("latency_ms"),
                    "total_ms": (perf_counter() - started) * 1000,
                },
            )
            self.evidence = evidence
            return Proposal(decision.action, decision.reason, evidence)

        try:
            proposals = await self.writer.propose(context, allowed_actions)
            if len(proposals) != 3:
                raise ValueError(
                    "Le rédacteur doit fournir exactement trois propositions"
                )
            selected = await self.openjev.rank_proposals(
                context, allowed_actions, proposals
            )
        except (OSError, ValueError, KeyError, TimeoutError, TypeError) as error:
            # Une panne du rédacteur ou du classement ne bloque pas la simulation :
            # OpenJEV reprend la décision directement sur le contexte autorisé.
            decision = await self.openjev.decide(context, allowed_actions)
            evidence = dict(decision.evidence or {})
            writer_evidence = getattr(self.writer, "evidence", {}) or {}
            evidence.update(
                decideur="openjev",
                redacteur=self.writer.model,
                decision_route="openjev_fallback",
                llm_called=True,
                fallback_reason=str(error),
                complexity=assessment.as_dict(),
                latences={
                    "redaction_ms": writer_evidence.get("latency_ms"),
                    "decision_ms": evidence.get("latency_ms"),
                    "total_ms": (perf_counter() - started) * 1000,
                },
            )
            self.evidence = evidence
            return Proposal(decision.action, decision.reason, evidence)

        writer_evidence = getattr(self.writer, "evidence", {}) or {}
        selected_evidence = dict(selected.evidence or {})
        proposal_records = [
            {
                "id": f"P{index}",
                "action": str(proposal.action),
                "reason": proposal.reason,
                "choices": dict((proposal.evidence or {}).get("choix", {})),
            }
            for index, proposal in enumerate(proposals, start=1)
        ]
        selected_evidence.update(
            decideur="openjev",
            redacteur=self.writer.model,
            decision_route="deliberative",
            llm_called=True,
            complexity=assessment.as_dict(),
            proposals=proposal_records,
            actions_proposees=[str(proposal.action) for proposal in proposals],
            latences={
                "redaction_ms": writer_evidence.get("latency_ms"),
                "decision_ms": selected_evidence.get("latency_ms"),
                "total_ms": (perf_counter() - started) * 1000,
            },
        )
        self.evidence = selected_evidence
        return Proposal(selected.action, selected.reason, selected_evidence)

    async def _legacy_decide(self, context, allowed_actions):
        """Maintient les anciens doubles de test et fournisseurs compatibles."""
        written = None
        failure = None
        try:
            written = await self.writer.decide(context, allowed_actions)
        except (OSError, ValueError, KeyError, TimeoutError) as error:
            failure = f"échec : {error}"

        choix = dict(written.evidence.get("choix", {})) if written else {}
        facts = context.facts
        if choix.get("raison"):
            facts = (*facts, "Mon raisonnement : " + str(choix["raison"]))
        if choix.get("croyance"):
            facts = (*facts, "Cause que je crois vraie : " + str(choix["croyance"]))
        if written and written.action in allowed_actions:
            label = LABELS.get(written.action, str(written.action))
            facts = (*facts, "Ce que j'envisage de faire : " + label)

        decision = await self.openjev.decide(
            replace(context, facts=facts, choices=()), allowed_actions
        )
        evidence = dict(decision.evidence)
        evidence.update(
            decideur="openjev",
            redacteur=self.writer.model,
            action_proposee_par_le_redacteur=str(written.action) if written else None,
            accord_redacteur=bool(written) and written.action == decision.action,
            redaction=written.evidence if written else failure,
            decision_route="legacy_compatibility",
            latences={
                "redaction_ms": (written.evidence or {}).get("latency_ms")
                if written
                else None,
                "decision_ms": decision.evidence.get("latency_ms"),
            },
        )
        if choix:
            evidence["choix"] = choix
        reason = choix.get("raison") or decision.reason
        self.evidence = evidence
        return Proposal(decision.action, reason, evidence)
