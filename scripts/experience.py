"""Rejouer le protocole de Corvale sans intervention et exporter les décisions."""

import argparse
import asyncio
from collections import Counter
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
ROUTES = ("fast", "deliberative", "openjev_fallback")
spec = importlib.util.spec_from_file_location("studio", ROOT / "scripts/corvale-studio.py")
studio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(studio)
log = studio.log


def monitor(calls):
    def count(event, args):
        if event == "urllib.Request":
            url = urlsplit(args[0])
            if url.hostname == "127.0.0.1" and url.port in (8791, 18901):
                calls[url.port, url.path] += 1

    sys.addaudithook(count)


async def simulate(folder, batch):
    from backend.agents.decisions import Context, current_actions
    from backend.agents.scheduler import Scheduler
    from backend.api.app import apply_overrides, decider, openjev_agents, openjev_step
    from backend.api.session import Live
    from backend.config import load_run
    from backend.simulation.baseline import Baseline
    from backend.simulation.world import Scenario

    opts = {"population": 20, "seed": 4207, "mode": "sync"}
    run = apply_overrides(load_run(Path("configs/runs/baseline.yaml")), opts)
    sim = Baseline(Scenario(run, Path("configs/scenarios/corvale_map.yaml")))
    agents = openjev_agents(sim.world.residents, 2)
    provider, label = decider({"model": "open-jev", "llm": "gemma3-1b"})
    log("Préchauffage hors mesure…")
    ctx = Context("demo", 8, 8, 8, "parent", "domicile", False, False, "maintenir")
    warm = await provider.decide(ctx, current_actions(ctx))
    studio.require(warm.evidence.get("decision_route") == "fast", "Préchauffage incomplet.")
    calls = Counter()
    monitor(calls)
    scheduler = Scheduler("sync", late="apply", serial=True)
    path = folder / "corvale.jsonl"
    errors = []
    expected = set()
    accepted = set()
    with path.open("x", encoding="utf-8") as stream:
        live = Live(sim, stream, folder / "memoire.sqlite3")
        try:
            live.assigned = dict.fromkeys(agents, label)
            live.evidence_path = folder / "preuves.jsonl"
            live.paused = False
            live.update()
            while sim.clock.tick < live.end:
                tick = sim.clock.tick
                if tick % 24 in sim.data["clock"]["decision_hours"]:
                    expected.update((a, tick) for a in agents)
                cursor = len(scheduler.journal)
                overrides = await openjev_step(live, scheduler, provider, agents)
                wave = scheduler.journal[cursor:]
                live.update(advance=True, overrides=overrides, inference=wave)
                for row in wave:
                    key = row["agent"], row["simulated_at"]
                    if row["status"] == "accepted" and row["agent"] in live.accepted:
                        accepted.add(key)
                    else:
                        errors.append({"agent": key[0], "heure": key[1], "statut": row["status"],
                                       "erreur": row.get("error", "")})
                        log("Décision non validée", key, row["status"], row.get("error", ""))
                if sim.clock.tick % 24 == 0:
                    log("Jour", sim.clock.tick // 24, "| décisions validées", len(accepted))
        finally:
            await scheduler.close()
            live.repo.close()

    last, rows = studio.read_part(path)
    totals = Counter(p["route"] for p in rows.values())
    valid = {k for k, p in rows.items() if p.get("verdict") == "accepte"} & accepted
    missing = sorted(expected - valid)
    report = {
        **opts,
        "lot": batch,
        "modele": label,
        "heures": last["tick"],
        "attendues": len(expected),
        "documentees": len(rows),
        "validees": len(valid),
        "absentes_ou_rejetees": missing,
        "erreurs": errors,
        "replis": [
            {"agent": x["agent"], "heure": x["simulated_at"],
             "motif": x["evidence"]["fallback_reason"]}
            for x in scheduler.journal if (x.get("evidence") or {}).get("fallback_reason")
        ],
        "ordonnanceur": dict(Counter(x["status"] for x in scheduler.journal)),
        "routes": {route: totals[route] for route in ROUTES},
        "requetes_openjev": calls[8791, "/v1/systemone"],
        "requetes_http_gemma": sum(v for (port, _), v in calls.items() if port == 18901),
        "requetes_generation": calls[18901, "/completion"],
        "reflexes_avec_llm_declare": sum(
            p.get("llm_appele") is True for p in rows.values() if p["route"] == "fast"
        ),
        "hors_reflexe": [
            {"agent": a, "heure": t, "route": p["route"], "verdict": p["verdict"],
             "action": p["action"], "complexite": p["complexite"],
             "messages": [f for f in p["faits"] if f.startswith("Message de ")]}
            for (a, t), p in rows.items() if p["route"] != "fast"
        ],
    }
    target = folder / "rapport.json"
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    log("Rapport :", target)
    log("Validées :", len(valid), "/", len(expected), "| routes :", report["routes"])
    log("Requêtes OpenJEV :", report["requetes_openjev"], "| HTTP Gemma :",
        report["requetes_http_gemma"], "| demandes de génération :", report["requetes_generation"])
    for row in report["hors_reflexe"]:
        log(row["agent"], row["heure"], "h", row["route"], row["action"], row["complexite"])
    if missing or totals["openjev_fallback"] or report["reflexes_avec_llm_declare"]:
        log("Attention : consulter les anomalies ou replis dans le rapport.")
        for row in report["replis"]:
            log("Repli :", row["agent"], row["heure"], "h", row["motif"])
    if not totals["deliberative"]:
        log("Aucune délibération documentée. Aucun scénario artificiel ajouté.")
    return path


def examples(path):
    found = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            frame = json.loads(line)
            for agent, info in frame["agents"].items():
                decision = info.get("decision") or {}
                proof = decision.get("preuve") or {}
                route = proof.get("route")
                if route in ROUTES and route not in found and proof.get("verdict") == "accepte":
                    found[route] = {"frame": frame, "agent": agent, "route": route}
    return list(found.values())


def capture(path):
    items = examples(path)
    if not items:
        log("Aucune décision validée à illustrer.")
        return
    out = path.parent / datetime.now().strftime("captures-%H%M%S-%f")
    out.mkdir()
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "images.json"
        source.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        cmd = [str(studio.RUNTIME / studio.L.GODOT), "--path", str(ROOT / "apps/godot"),
               "--resolution", "1600x900", "res://CaptureV2.tscn", "--", str(source), str(out)]
        subprocess.run(cmd, timeout=60, check=True, env=studio.L.envlocal())
    for item in items:
        png = out / (item["route"] + ".png")
        studio.require(png.is_file() and png.stat().st_size > 0, "Capture absente : " + str(png))
        log("Capture :", png)
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--captures", action="store_true", help="Dernière partie, sans modèles")
    args = parser.parse_args()
    studio.require(Path.cwd() == ROOT, "Lancer depuis la racine du projet.")
    sys.path.insert(0, str(ROOT))
    studio.L = studio.module(
        "fievre-local-v2", "fb5e69f56863af765f09420ea771d4d45ca5a09d45a443284140fc8b22ec6fd4"
    )
    if args.captures:
        path = studio.latest()
    else:
        studio.require(not any(studio.L.port_open(p) for p in (8791, 18901)),
                       "Fermer les anciens serveurs de modèles.")
        batch = studio.chosen_batch()
        folder = studio.RUNTIME / "demos" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        folder.mkdir(parents=True)
        log("Corvale | graine 4207 | lot", batch, "|", folder)
        with studio.gemma(), studio.openjev(batch):
            path = asyncio.run(simulate(folder, batch))
    try:
        capture(path)
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        log("Échec des captures. Enregistrement conservé :", path, exc)
        log("Réessai sans inférence : python -B scripts/experience.py --captures")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
