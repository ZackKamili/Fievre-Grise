"""Décision structurée par un modèle génératif servi par llama.cpp.

Le gabarit de conversation propre à chaque modèle est appliqué par le serveur
(`/apply-template`), puis la génération est contrainte par un schéma JSON qui
n'autorise que les actions permises. Le moteur valide ensuite l'action.
"""

import asyncio
import json
from dataclasses import asdict
from urllib.request import ProxyHandler, Request, build_opener

from .decisions import EXTENDED, ROUTINE, Action, Proposal, observed_context
from .openjev_adapter import LABELS
from .providers.llamacpp import LlamaCpp

EXTENDED_ACTIONS = {ROUTINE[name] for name in EXTENDED}

INSTRUCTIONS = (
    "Tu décides de l'action d'un habitant fictif de la ville de Corvale pendant "
    "une épidémie. Utilise seulement le contexte fourni. Réponds avec un objet "
    "JSON contenant uniquement la clé action."
)
AUTONOMY = (
    "Tu es un habitant fictif de la ville de Corvale pendant une épidémie. "
    "Reste dans ton personnage. Utilise seulement ce que tu sais : ton contexte, "
    "tes souvenirs, ta dernière décision et les messages que tu as reçus. "
    "Choisis ton action et explique-la en une phrase courte dans raison. "
    "Indique la cause que tu crois vraie (croyance) : tu peux changer d'avis si "
    "un message reçu te convainc, ou garder ton opinion. Choisis qui tu préviens "
    "(prevenir, ou personne) et écris dans message, avec tes propres mots, la "
    "phrase que tu lui dis (vide si tu ne préviens personne). Choisis où tu vas "
    "(aller, ou nulle_part). Ne choisis que parmi les valeurs proposées. "
    "Réponds en JSON."
)


class ChatDecision:
    def __init__(self, model: str, port: int, sha256: str | None = None):
        self.model = model
        self.port = port
        self.sha256 = sha256
        self.provider = LlamaCpp(port)
        self.evidence = {}

    def _template(self, messages, timeout):
        request = Request(
            f"http://127.0.0.1:{self.port}/apply-template",
            json.dumps(
                {
                    "messages": messages,
                    "chat_template_kwargs": {"enable_thinking": False},
                }
            ).encode(),
            {"Content-Type": "application/json"},
        )
        with build_opener(ProxyHandler({})).open(request, timeout=timeout) as reply:
            return json.load(reply)["prompt"]

    async def propose(self, context, allowed_actions):
        """Génère trois propositions distinctes et strictement structurées."""
        item_properties = {
            "action": {"type": "string", "enum": [str(a) for a in allowed_actions]},
            "raison": {"type": "string", "minLength": 1, "maxLength": 160},
        }
        required = ["action", "raison"]
        for name, values in context.choices:
            if not values:
                raise ValueError(f"Aucune option disponible pour {name}")
            item_properties[name] = {"type": "string", "enum": list(values)}
            required.append(name)
            if name == "prevenir":
                item_properties["message"] = {
                    "type": "string",
                    "maxLength": 200,
                }
                required.append("message")

        item_schema = {
            "type": "object",
            "required": required,
            "additionalProperties": False,
            "properties": item_properties,
        }
        schema = {
            "type": "object",
            "required": ["proposals"],
            "additionalProperties": False,
            "properties": {
                "proposals": {
                    "type": "array",
                    "minItems": 3,
                    "maxItems": 3,
                    "items": item_schema,
                }
            },
        }
        payload = {
            "contexte": observed_context(context),
            "actions": (
                {str(a): LABELS.get(a, str(a)) for a in allowed_actions}
                if any(action in EXTENDED_ACTIONS for action in allowed_actions)
                else [str(a) for a in allowed_actions]
            ),
        }
        data = json.dumps(payload, ensure_ascii=False)
        instructions = (
            "Tu es un habitant fictif de Corvale. Analyse uniquement le contexte "
            "fourni et les options autorisées. Génère exactement trois propositions "
            "plausibles et réellement distinctes. Chaque proposition doit contenir "
            "une action autorisée et une justification courte. N'invente aucun fait, "
            "personne, lieu ou connaissance. Si plusieurs actions sont possibles, "
            "explore des choix différents ; sinon, différencie les choix annexes. "
            "Pour prevenir, rédige un message naturel et bref. Retourne uniquement "
            "le JSON demandé, sans texte autour."
        )
        messages = [
            {"role": "system", "content": instructions},
            {"role": "user", "content": data},
        ]
        prompt = await asyncio.to_thread(self._template, messages, 10)
        self.evidence = {
            "model": self.model,
            "model_sha256": self.sha256,
            "prompt": prompt,
        }
        result = await self.provider.generate(
            prompt, schema, timeout=35, max_tokens=720
        )
        decoded = json.loads(result.text)
        if not isinstance(decoded, dict) or set(decoded) != {"proposals"}:
            raise ValueError("Réponse de propositions invalide")
        items = decoded["proposals"]
        if not isinstance(items, list) or len(items) != 3:
            raise ValueError("Le modèle doit générer exactement trois propositions")

        expected = set(required)
        allowed = {str(action) for action in allowed_actions}
        options = {name: set(values) for name, values in context.choices}
        proposals = []
        signatures = set()
        for index, item in enumerate(items, start=1):
            if not isinstance(item, dict) or set(item) != expected:
                raise ValueError(f"Proposition P{index} : structure invalide")
            action = item["action"]
            reason = item["raison"].strip() if isinstance(item["raison"], str) else ""
            if action not in allowed or not reason:
                raise ValueError(f"Proposition P{index} : action ou raison invalide")
            choices = {}
            for name, values in options.items():
                value = item[name]
                if value not in values:
                    raise ValueError(f"Proposition P{index} : option {name} interdite")
                choices[name] = value
            if "message" in item_properties:
                message = item["message"]
                if not isinstance(message, str) or len(message) > 200:
                    raise ValueError(f"Proposition P{index} : message invalide")
                choices["message"] = message.strip()
            choices["raison"] = reason[:160]
            signature = (
                action,
                tuple(
                    sorted(
                        (key, value)
                        for key, value in choices.items()
                        if key not in {"raison", "message"}
                    )
                ),
            )
            signatures.add(signature)
            proposals.append(
                Proposal(
                    Action(action),
                    reason[:160],
                    {
                        "choix": choices,
                        "candidate_id": f"P{index}",
                        "model": self.model,
                        "latency_ms": result.latency_ms,
                        "input_tokens": result.input_tokens,
                        "output_tokens": result.output_tokens,
                    },
                )
            )
        if len(signatures) < 2:
            raise ValueError(
                "Les trois propositions ne sont pas suffisamment distinctes"
            )

        self.evidence.update(
            {
                "latency_ms": result.latency_ms,
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
                "proposal_count": len(proposals),
            }
        )
        return proposals

    async def decide(self, context, allowed_actions):
        schema = {
            "type": "object",
            "required": ["action"],
            "additionalProperties": False,
            "properties": {"action": {"enum": list(allowed_actions)}},
        }
        if context.choices:
            schema["properties"]["raison"] = {"type": "string", "maxLength": 160}
            schema["required"].append("raison")
            for name, values in context.choices:
                schema["properties"][name] = {"enum": list(values)}
                schema["required"].append(name)
                if name == "prevenir":
                    schema["properties"]["message"] = {
                        "type": "string",
                        "maxLength": 200,
                    }
                    schema["required"].append("message")
        payload = {
            "contexte": observed_context(context),
            "actions": list(allowed_actions),
        }
        if any(action in EXTENDED_ACTIONS for action in allowed_actions):
            # Scénario étendu : le sens de chaque action, en français.
            payload["actions"] = {
                str(a): LABELS.get(a, str(a)) for a in allowed_actions
            }
        data = json.dumps(payload, ensure_ascii=False)
        messages = [
            {
                "role": "system",
                "content": AUTONOMY if context.choices else INSTRUCTIONS,
            },
            {"role": "user", "content": data},
        ]
        prompt = await asyncio.to_thread(self._template, messages, 10)
        self.evidence = {
            "model": self.model,
            "model_sha256": self.sha256,
            "prompt": prompt,
        }
        result = await self.provider.generate(
            prompt, schema, timeout=30, max_tokens=220 if context.choices else 32
        )
        self.evidence.update(asdict(result))
        decoded = json.loads(result.text)
        expected = {"action"}
        if context.choices:
            expected |= {"raison"} | {name for name, _ in context.choices}
            if any(name == "prevenir" for name, _ in context.choices):
                expected.add("message")
        if not isinstance(decoded, dict) or set(decoded) != expected:
            raise ValueError("Réponse structurée invalide")
        reason = "Choix du modèle " + self.model
        if context.choices:
            self.evidence["choix"] = {k: v for k, v in decoded.items() if k != "action"}
            reason = str(decoded["raison"]).strip()[:160] or reason
        return Proposal(Action(decoded["action"]), reason, self.evidence)
