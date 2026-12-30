"""Mesure locale FIÈVRE GRISE V2. Placer à côté de fievre-local-v2.py.
Depuis source-v1 : python -B <chemin>/mesurer-corvale-v2.py
Aucun changement du dépôt. Résultats dans fg-runtime-v2/mesures.
"""
import argparse
import asyncio
from collections import Counter
from contextlib import ExitStack
from dataclasses import replace
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
from statistics import median
import sys
import tempfile
from time import perf_counter
from urllib.parse import urlsplit

ROOT = Path.cwd().resolve()
RUNTIME = ROOT.parent / "fg-runtime-v2"
AGENT = "parent_quartier_bas_01"
CALLS = Counter()
QUESTIONS = []
ROWS = []


def log(*args):
    print(*args, flush=True)


def observe(event, args):
    if event != "urllib.Request":
        return
    url = urlsplit(args[0])
    if url.hostname != "127.0.0.1" or url.port not in (8791, 18901):
        return
    CALLS[url.port, url.path] += 1
    if url.path == "/v1/systemone" and args[1]:
        questions = json.loads(args[1]).get("questions", {})
        QUESTIONS.append({k: len(v.get("criteria", {})) for k, v in questions.items()})


def begin():
    CALLS.clear()
    QUESTIONS.clear()
    return perf_counter()


def record(case, expected, start, proposal, accepted, error=None, end=None):
    elapsed = round(((end or perf_counter()) - start) * 1000, 2)
    ev = (proposal.evidence or {}) if proposal else {}
    route = ev.get("decision_route")
    oj = CALLS[8791, "/v1/systemone"]
    gens = CALLS[18901, "/completion"]
    http = sum(n for (port, _), n in CALLS.items() if port == 18901)
    props = ev.get("proposals", [])
    chosen = ev.get("selected_proposal_id")
    action = str(proposal.action) if proposal else None
    valid = bool(accepted and route == expected and oj == 1 and not error)
    if expected == "fast":
        valid &= http == 0 and ev.get("llm_called") is False
    else:
        valid &= (gens == 1 and ev.get("llm_called") is True and len(props) == 3
                  and any(p["id"] == chosen and p["action"] == action for p in props))
    row = dict(cas=case, attendu=expected, route=route, duree_ms=elapsed,
               openjev=oj, questions=list(QUESTIONS), requetes_llm=http, generations=gens,
               action=action, accepte=accepted, conforme=valid, complexite=ev.get("complexity"),
               choix=chosen, actions=[p["action"] for p in props], scores=ev.get("proposal_scores"),
               latences=ev.get("latences"), erreur=error or ev.get("fallback_reason"))
    ROWS.append(row)
    log(f"{case:21s} {elapsed/1000:6.2f} s | {route} | OpenJEV={oj} | HTTP LLM={http} "
        f"| générations={gens} | {action} | {'OK' if valid else 'À VÉRIFIER'}")
    if row["erreur"]:
        log("  Détail :", row["erreur"])
    if chosen:
        log("  Propositions :", row["actions"], "| choix :", chosen, "| scores :", row["scores"])
    if QUESTIONS and case.startswith("Corvale"):
        log("  Options par question :", QUESTIONS)


async def control(provider, complex_case, label):
    from backend.agents.decisions import Context, current_actions, ActionValidator
    ctx = Context("demo", 8, 8, 8, "parent", "domicile", False, False, "maintenir")
    if complex_case:
        ctx = replace(ctx, facts=("Message de voisin_1 à 7 h : « Je me méfie du puits. »",
                                  "Message de voisin_2 à 7 h : « Restons prudents. »",
                                  "Ma dernière décision (6 h) : maintenir."),
                      memories=("J'ai échangé avec mes voisins.", "Je suis chez moi.", "J'ai lu les deux messages."))
    allowed = current_actions(ctx)
    expected = "deliberative" if complex_case else "fast"
    proposal = None
    start = begin()
    try:
        proposal = await provider.decide(ctx, allowed)
        ActionValidator().validate(proposal, ctx, allowed, ctx)
    except Exception as exc:
        record(label, expected, start, proposal, False, repr(exc))
        return
    record(label, expected, start, proposal, True)


async def simulation(provider, complex_case):
    from backend.api.app import openjev_step, decision_context
    from backend.api.session import Live
    from backend.agents.decisions import ROUTINE, current_actions
    from backend.agents.scheduler import Scheduler
    from backend.simulation.baseline import Baseline
    from backend.simulation.world import Scenario
    from backend.config import load_run
    case, expected = ("Corvale messages", "deliberative") if complex_case else ("Corvale simple", "fast")
    sim = Baseline(Scenario(load_run(Path("configs/runs/baseline.yaml")), Path("configs/scenarios/corvale_map.yaml")))
    with tempfile.TemporaryDirectory() as tmp:
        live = Live(sim, None, Path(tmp) / "controle.sqlite3")
        scheduler = Scheduler("sync")
        try:
            live.paused = False
            live.assigned = {AGENT: "openjev+gemma3-1b"}
            sim.clock.tick = 8
            if complex_case:
                # Stimuli de test explicites, sans modifier les données du scénario.
                peers = sorted(set(sim.world.residents) - {AGENT})
                live.inbox[AGENT] = [(6, peers[0], "Je me méfie du puits."),
                                     (7, peers[1], "Je pense aux contacts rapprochés.")]
                live.claims[AGENT] = {"puits": (peers[0], 6), "contact_rapproche": (peers[1], 7)}
                live.decisions[AGENT] = {"tick": 6, "action": "maintenir"}
            ctx = decision_context(live, AGENT, autonomy=True)
            allowed = tuple(a for a in ROUTINE.values() if a in current_actions(ctx))
            if not complex_case:
                # Même agent et mêmes actions, sans les questions sociales.
                # Comparaison diagnostique uniquement, jamais appliquée au monde.
                s = begin()
                proposal = None
                try:
                    from backend.agents.decisions import ActionValidator
                    proposal = await provider.decide(replace(ctx, choices=()), allowed)
                    ActionValidator().validate(proposal, ctx, allowed, ctx)
                    record("Corvale action seule", "fast", s, proposal, True)
                except Exception as exc:
                    record("Corvale action seule", "fast", s, proposal, False, repr(exc))
            s = begin()
            proposal = None
            try:
                overrides = await openjev_step(live, scheduler, provider, [AGENT])
                end = perf_counter()
                if AGENT not in overrides:
                    last = scheduler.journal[-1] if scheduler.journal else {}
                    raise RuntimeError(last.get("error") or last.get("status") or "Décision absente")
                proposal = overrides[AGENT][0]
                live.update(advance=True, overrides=overrides)
                record(case, expected, s, proposal, AGENT in live.accepted, end=end)
            except Exception as exc:
                record(case, expected, s, proposal, False, repr(exc))
        finally:
            await scheduler.close()
            live.repo.close()


async def measure(n):
    from backend.api.app import decider
    provider, _ = decider({"model": "open-jev", "llm": "gemma3-1b"})
    await control(provider, False, "Premier réflexe")
    await control(provider, True, "Première délibération")
    for i in range(n):
        log(f"--- Paire {i+1}/{n} ---")
        for complex_case in ((False, True) if i % 2 == 0 else (True, False)):
            await control(provider, complex_case, "Délibération" if complex_case else "Réflexe")
    await simulation(provider, False)
    await simulation(provider, True)


def report(n):
    medians = {}
    for label in ("Réflexe", "Délibération"):
        values = [r["duree_ms"] for r in ROWS if r["cas"] == label and r["conforme"]]
        if len(values) == n:
            medians[label] = round(median(values), 2)
            log(f"{label} à chaud | médiane {medians[label]/1000:.3f} s | {n} essais conformes")
        else:
            log(f"{label} : {len(values)}/{n} essais conformes, médiane non publiée.")
    dest = RUNTIME / "mesures"
    dest.mkdir(exist_ok=True)
    file = dest / datetime.now().strftime("corvale-%Y%m%d-%H%M%S-%f.json")
    ok = len(ROWS) == 2*n + 5 and all(r["conforme"] for r in ROWS)
    with file.open("x", encoding="utf-8") as f:
        json.dump(dict(date=datetime.now().astimezone().isoformat(), controle_ok=ok,
                       protocole="Deux premiers appels exclus. Contrôles fixes alternés. Corvale à 8 h avec et sans messages injectés.",
                       medianes_ms=medians, mesures=ROWS), f, indent=2, ensure_ascii=False)
    log("Rapport :", file)
    log("BILAN :", "OK" if ok else "À VÉRIFIER")
    return ok


def launch(n):
    path = Path(__file__).resolve().with_name("fievre-local-v2.py")
    if not path.is_file():
        raise RuntimeError("Place ce fichier à côté de fievre-local-v2.py dans Téléchargements.")
    data = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(data).hexdigest() != "fb5e69f56863af765f09420ea771d4d45ca5a09d45a443284140fc8b22ec6fd4":
        raise RuntimeError("Version du lanceur différente. Conserve le fichier d'origine.")
    spec = importlib.util.spec_from_file_location("runtime_fievre", path)
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    work = RUNTIME / "work"
    env = launcher.envlocal()
    src = work / "openjev-src"
    py = work / "openjev-venv/Scripts/python.exe"
    if not py.is_file() or not (ROOT / "backend/agents/complexity.py").is_file():
        raise RuntimeError("Lance la commande depuis source-v1 après le premier test des services.")
    if any(launcher.port_open(p) for p in (8791, 18901)):
        raise RuntimeError("Un serveur est déjà lancé. Ferme-le pour isoler le premier appel.")
    oj = [str(py), "-B", "-m", "jev.server", "--checkpoint", str(work / "openjev-checkpoint-local"),
          "--device", "cuda:0", "--max-length", "4096", "--batch-size", "1", "--no-prefix-cache",
          "--host", "127.0.0.1", "--port", "8791"]
    llm = [str(RUNTIME / launcher.RUNNER), "-m", str(RUNTIME / launcher.GEMMA),
           "--host", "127.0.0.1", "--port", "18901", "-c", "2048", "-np", "1", "-ngl", "0", "-t", "6"]
    with ExitStack() as stack:
        stack.enter_context(launcher.service("OpenJEV", oj, src, 8791, env))
        stack.enter_context(launcher.service("Gemma", llm, work / "llamacpp-cuda", 18901, env))
        sys.path.insert(0, str(ROOT))
        sys.addaudithook(observe)
        try:
            asyncio.run(measure(n))
        finally:
            if ROWS:
                ok = report(n)
        return 0 if ok else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paires", type=int, default=5, choices=range(3, 11))
    try:
        sys.exit(launch(parser.parse_args().paires))
    except Exception as exc:
        log("ARRÊT :", type(exc).__name__, str(exc))
        sys.exit(1)
