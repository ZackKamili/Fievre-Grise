"""Contrôle A/B OpenJEV et lancement local de Corvale depuis source-v1.
Placer ce fichier près de fievre-local-v2.py et mesurer-corvale-v2.py.
Modes : interface, bilan, revoir, comparer, jeu. Le choix du lot ne s'applique qu'à ce lanceur.
"""
import argparse
from collections import Counter
import asyncio
from contextlib import contextmanager
from datetime import datetime
import hashlib
import importlib.util
import json
import math
from pathlib import Path
from statistics import median
import subprocess as sp
import sys
import time
from urllib.request import Request, ProxyHandler, build_opener

ROOT = Path.cwd()
RUNTIME = ROOT.parent / "fg-runtime-v2"
WORK = RUNTIME / "work"
OUT = RUNTIME / "mesures"
HTTP = build_opener(ProxyHandler({}))
URL = "http://127.0.0.1:8791/v1/systemone"
MODE = ("complet", "action", "classement")


def log(*values):
    print(*values, flush=True)


def require(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def module(name, checksum):
    path = Path(__file__).resolve().with_name(name + ".py")
    require(path.is_file(), "Fichier à placer à côté du lanceur : " + path.name)
    raw = path.read_bytes().replace(b"\r\n", b"\n")
    require(hashlib.sha256(raw).hexdigest() == checksum, "Version différente : " + path.name)
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


PATCH = 'diff --git a/apps/godot/game/Hud.gd b/apps/godot/game/Hud.gd\nindex f3f6a0f..bb530b1 100644\n--- a/apps/godot/game/Hud.gd\n+++ b/apps/godot/game/Hud.gd\n@@ -105,7 +105,7 @@ func _build_top() -> void:\n \tline.add_child(gap)\n \ttop_status = UiTheme.label("Connexion…", 16, UiTheme.MUTED)\n \tline.add_child(top_status)\n-\t# Paramètres du run : population, mode de temps, décideurs, systèmes.\n+\t# Corvale · population, mode de temps, décideurs, systèmes.\n \tvar run_line := HBoxContainer.new()\n \trun_line.add_theme_constant_override("separation", 10)\n \tcolumn.add_child(run_line)\n@@ -172,7 +172,7 @@ func _run_text(frame: Dictionary) -> String:\n \t\tdeciders.append("%s %d" % ["règles" if who == "rules" else Session.decider_label(who), counts[who]])\n \tvar parts := PackedStringArray(["%d habitants" % frame.agents.size()])\n \tif Session.is_replay():\n-\t\tparts.append("rejeu d\'une archive scellée (aucun modèle appelé)")\n+\t\tparts.append("rejeu · sans inférence")\n \telse:\n \t\tparts.append("asynchrone" if str(Session.options.get("temporal", "sync")) == "async" else "synchrone")\n \t\tif Session.options.has("seed"):\n@@ -182,12 +182,12 @@ func _run_text(frame: Dictionary) -> String:\n \t\tvar sy: Dictionary = frame.systems\n \t\tparts.append("Kafka actif" if sy.get("kafka", false) else "Kafka inactif")\n \t\tparts.append("mémoire %s" % ("BGE-M3" if str(sy.get("memoire", "")).begins_with("bge") else "lexicale"))\n-\treturn "Paramètres du run : " + " · ".join(parts)\n+\treturn "Corvale · " + " · ".join(parts)\n \n \n func _build_side() -> void:\n \tvar panel := _panel(Control.PRESET_RIGHT_WIDE)\n-\tpanel.offset_left = -360\n+\tpanel.offset_left = -398\n \tpanel.offset_right = -16\n \tpanel.offset_top = 196\n \tpanel.offset_bottom = -16\n@@ -205,7 +205,7 @@ func _build_side() -> void:\n \tcolumn.add_child(inspector)\n \tcolumn.add_child(UiTheme.label("Événements récents", 18))\n \tevents = RichTextLabel.new()\n-\tevents.custom_minimum_size.y = 170\n+\tevents.custom_minimum_size.y = 115\n \tcolumn.add_child(events)\n \n \n@@ -381,7 +381,9 @@ func show_end(frame: Dictionary) -> void:\n \tvar point: Dictionary = frame.curve.back()\n \tvar population: int = frame.agents.size()\n \tvar infected := population - int(point.S)\n-\tvar text := "[b]%s[/b], %d habitants.\\n\\n" % [UiTheme.clock_text(int(frame.tick)), population]\n+\tvar hours := int(frame.tick)\n+\tvar duration := "%d jours simulés" % int(hours / 24.0) if hours % 24 == 0 else "%d h simulées" % hours\n+\tvar text := "[b]%s[/b] · %d habitants\\n\\n" % [duration, population]\n \ttext += "Infections cumulées : [b]%d[/b] (%.0f %%)\\n" % [infected, 100.0 * infected / maxf(population, 1)]\n \ttext += "État final : S %d · E %d · I %d · R %d\\n" % [point.S, point.E, point.I, point.R]\n \ttext += "Consensus final : %.0f %%\\n" % (float(point.consensus) * 100)\n@@ -419,11 +421,86 @@ func set_online(online: bool) -> void:\n \t_refresh_buttons(online)\n \n \n+## Les preuves V2 décrivent le dernier choix, indépendamment du modèle affecté.\n+func _route_text(proof: Dictionary) -> String:\n+\tvar route := str(proof.get("route", ""))\n+\tvar title := ""\n+\tmatch route:\n+\t\t"fast":\n+\t\t\ttitle = "[color=#86dfbc]RÉFLEXE[/color]"\n+\t\t"deliberative":\n+\t\t\ttitle = "[color=#82d8e5]DÉLIBÉRATION[/color]"\n+\t\t"openjev_fallback":\n+\t\t\ttitle = "[color=#ffb879]REPLI OPENJEV[/color]"\n+\t\t_:\n+\t\t\treturn ""\n+\tvar text := "\\n[b]" + title + "[/b]"\n+\tvar times: Dictionary = proof.get("latences", {})\n+\tif times.get("total_ms") != null:\n+\t\ttext += "   %.2f s" % (float(times.total_ms) / 1000.0)\n+\ttext += "\\n"\n+\tif proof.get("llm_appele") == false:\n+\t\ttext += "OpenJEV seul · 0 appel LLM\\n"\n+\telif route == "openjev_fallback":\n+\t\ttext += "LLM sollicité · décision directe\\n"\n+\telif proof.get("llm_appele") == true:\n+\t\ttext += "%s + OpenJEV\\n" % Session.decider_label(str(proof.get("modele", "LLM")))\n+\tvar metrics: Dictionary = proof.get("complexite", {})\n+\tif metrics.has("score") and metrics.has("threshold"):\n+\t\ttext += "Complexité %d · seuil %d\\n" % [int(metrics.score), int(metrics.threshold)]\n+\tvar verdict := str(proof.get("verdict", ""))\n+\tif verdict == "accepte":\n+\t\ttext += "[color=#86dfbc]Action validée par Python[/color]\\n"\n+\telif verdict == "repli":\n+\t\ttext += "[color=#ffb879]Action rejetée · règle appliquée[/color]\\n"\n+\treturn text\n+\n+\n+func _v2_scores(proof: Dictionary) -> String:\n+\tvar scores: Dictionary = proof.get("scores", {})\n+\tvar chosen := str(proof.get("action", ""))\n+\tvar labels := {}\n+\tvar ranked := str(proof.route) == "deliberative"\n+\tif ranked:\n+\t\tchosen = str(proof.get("proposition_retenue", ""))\n+\t\tfor proposal in proof.get("propositions", []):\n+\t\t\tvar code := str(proposal.get("action", ""))\n+\t\t\tlabels[str(proposal.get("id", ""))] = ACTION_NAMES.get(code, code)\n+\tvar text := ""\n+\tif not scores.is_empty():\n+\t\ttext += SECTION % ("Propositions · OpenJEV" if ranked else "Actions · OpenJEV")\n+\t\tvar ids := scores.keys()\n+\t\tids.sort_custom(func(a, b): return float(scores[a]) > float(scores[b]))\n+\t\tfor key in ids:\n+\t\t\tvar id := str(key)\n+\t\t\tvar caption := str(labels.get(id, ACTION_NAMES.get(id, id)))\n+\t\t\tvar prefix := id + " · " if ranked else ""\n+\t\t\tvar row := "%s%s · %.2f %%" % [prefix, caption.replace("[", "[lb]"), float(scores[key]) * 100.0]\n+\t\t\tif id == chosen:\n+\t\t\t\trow = "[color=#86dfbc][b]" + row + "[/b][/color]"\n+\t\t\ttext += row + "\\n"\n+\t\tif ranked and ids.size() >= 2:\n+\t\t\ttext += "Écart en tête · %.2f pts\\n" % (100.0 * (float(scores[ids[0]]) - float(scores[ids[1]])))\n+\tvar times: Dictionary = proof.get("latences", {})\n+\tif times.get("decision_ms") != null:\n+\t\ttext += "OpenJEV · %.2f s\\n" % (float(times.decision_ms) / 1000.0)\n+\tif proof.get("llm_appele") == true and times.get("redaction_ms") != null:\n+\t\ttext += "Génération · %.2f s\\n" % (float(times.redaction_ms) / 1000.0)\n+\tvar hits: Array = proof.get("souvenirs", [])\n+\tif not hits.is_empty():\n+\t\ttext += "Souvenirs consultés · %d\\n" % hits.size()\n+\t\tfor hit in hits.slice(0, 3):\n+\t\t\ttext += "· " + str(hit).left(90).replace("[", "[lb]") + "\\n"\n+\treturn text\n+\n+\n ## Dossier de preuve d\'une décision de modèle : texte rédigé, souvenirs,\n ## scores d\'OpenJEV pour chaque action, verdict du validateur.\n func _evidence_text(proof: Dictionary) -> String:\n \tif proof.is_empty():\n \t\treturn ""\n+\tif not _route_text(proof).is_empty():\n+\t\treturn _v2_scores(proof)\n \tvar text := "\\n[b]Preuves[/b]\\n"\n \ttext += "Rédigé par %s · décidé par %s\\n" % [Session.decider_label(str(proof.get("modele", "?"))), "OpenJEV 2B" if str(proof.get("decideur", "")) == "openjev" else Session.decider_label(str(proof.get("decideur", "?")))]\n \tvar written: Dictionary = proof.get("texte", {})\n@@ -503,13 +580,16 @@ func update_frame(frame: Dictionary) -> void:\n \tset_online(Session.online)\n \tchart.frame = frame\n \tchart.queue_redraw()\n-\tif resident_ids.size() != frame.agents.size():\n+\tif resident_ids.size() != frame.agents.size() or tick < 2:\n \t\t_refresh_residents(frame)\n \t_refresh_inspector(frame)\n \tvar feed := ""\n \tvar kinds := {"message": "Message", "belief": "Croyance", "exposure": "Exposition", "command": "Intervention"}\n \tfor event in frame.activity:\n-\t\tfeed += "%d h  %s · %s\\n" % [int(event.tick), kinds.get(event.kind, event.kind), str(event.get("source", event.get("agent", ""))).replace("_", " ")]\n+\t\tvar origin := str(event.get("source", event.get("agent", "")))\n+\t\tif origin.begins_with("alerte:"):\n+\t\t\torigin = origin.get_slice(":", 1)\n+\t\tfeed += "%d h  %s · %s\\n" % [int(event.tick), kinds.get(event.kind, event.kind), origin.replace("_", " ")]\n \tevents.text = feed if feed != "" else "En attente des premiers événements."\n \n \n@@ -518,8 +598,11 @@ func _refresh_residents(frame: Dictionary) -> void:\n \tresident_ids.sort()\n \tresidents.clear()\n \tfor id in resident_ids:\n-\t\tresidents.add_item(str(id).replace("_", " "))\n+\t\tvar hybrid := str(frame.agents[id].get("provider", "rules")).begins_with("openjev+")\n+\t\tresidents.add_item(("IA · " if hybrid else "") + str(id).replace("_", " "))\n \t\tresidents.set_item_metadata(residents.item_count - 1, id)\n+\t\tif id == selected:\n+\t\t\tresidents.select(residents.item_count - 1)\n \n \n func select(agent_id: String) -> void:\n@@ -539,9 +622,12 @@ func _refresh_inspector(frame: Dictionary) -> void:\n \tvar state := str(agent.state)\n \tvar color: Color = UiTheme.STATES.get(state, Color.WHITE)\n \tvar source := str(agent.get("provider", "rules"))\n-\tvar provider := "Agent à règles" if source == "rules" else "[color=#81d4db]Décidé par %s[/color]" % Session.decider_label(source)\n+\tvar provider := "Agent à règles" if source == "rules" else "[color=#81d4db]Profil %s[/color]" % Session.decider_label(source)\n \tvar text := "[b]%s[/b]\\n%s · %s\\n" % [str(selected).replace("_", " "), str(agent.profile).capitalize(), provider]\n \ttext += "[color=#%s]%s[/color] · %s\\n\\n" % [color.to_html(false), UiTheme.STATE_NAMES.get(state, state), str(agent.location).replace("_", " ")]\n+\tif agent.decision is Dictionary:\n+\t\tvar proof: Dictionary = agent.decision.get("preuve", {})\n+\t\ttext += _route_text(proof)\n \ttext += SECTION % "Croyance"\n \ttext += "Cause retenue : %s\\nConfiance : %.0f %%\\n" % [str(agent.beliefs.cause_presumee).replace("_", " "), float(agent.trust) * 100]\n \tvar extended: Dictionary = agent.get("etendu", {})\n@@ -555,7 +641,7 @@ func _refresh_inspector(frame: Dictionary) -> void:\n \t\ttext += " · ".join(parts) + "\\n"\n \tif agent.decision is Dictionary:\n \t\ttext += SECTION % "Décision et justification"\n-\t\ttext += "[b]%s[/b]\\n« %s »\\n" % [ACTION_NAMES.get(str(agent.decision.action), str(agent.decision.action)), agent.decision.reason]\n+\t\ttext += "[b]%s[/b]\\n« %s »\\n" % [ACTION_NAMES.get(str(agent.decision.action), str(agent.decision.action)), str(agent.decision.reason).replace("[", "[lb]")]\n \t\tvar choix: Dictionary = agent.decision.get("choix", {})\n \t\tvar lines := {\n \t\t\t"croyance": "Croit désormais : %s",\ndiff --git a/apps/godot/game/Session.gd b/apps/godot/game/Session.gd\nindex 28778f3..3fbc66b 100644\n--- a/apps/godot/game/Session.gd\n+++ b/apps/godot/game/Session.gd\n@@ -177,7 +177,7 @@ func panel_vram(panel: Array, with_openjev: bool) -> int:\n \n func decider_label(name: String) -> String:\n \tif name.begins_with("openjev+"):\n-\t\treturn "OpenJEV 2B (action) + %s (rédaction)" % decider_label(name.trim_prefix("openjev+"))\n+\t\treturn "OpenJEV 2B + %s" % decider_label(name.trim_prefix("openjev+"))\n \tif name == "openjev":\n \t\treturn "OpenJEV 2B"\n \treturn str(MODELS[name].nom) if MODELS.has(name) else name\n'


def stop_owned(proc):
    """Ne cible que l'arbre de processus lancé par cette instance."""
    if proc.poll() is not None:
        return
    if sys.platform == "win32":
        # Le lanceur de venv sous Windows peut avoir un interpréteur enfant.
        import os
        exe = Path(os.environ["SystemRoot"]) / "System32/taskkill.exe"
        sp.run([str(exe), "/PID", str(proc.pid), "/T", "/F"], capture_output=True, timeout=15)
    if proc.poll() is None:
        proc.terminate()
    try:
        proc.wait(timeout=10)
    except sp.TimeoutExpired:
        proc.kill()
        proc.wait()


@contextmanager
def managed(name, cmd, cwd, port, env):
    require(not L.port_open(port), f"Port {port} occupé avant démarrage. Aucun processus tiers arrêté.")
    logfile = RUNTIME / f"{name}-{time.time_ns()}.log"
    log(f"Démarrage {name} sur 127.0.0.1:{port} | {logfile.name}")
    with logfile.open("xb") as out:
        child = sp.Popen(cmd, cwd=cwd, env=env, stdout=out, stderr=sp.STDOUT, stdin=sp.DEVNULL)
        try:
            limit = time.monotonic() + 240
            while time.monotonic() < limit and child.poll() is None:
                try:
                    with HTTP.open(f"http://127.0.0.1:{port}/health", timeout=2) as r:
                        ready = json.load(r).get("status") in ("ready", "ok")
                    if ready and child.poll() is None:
                        break
                except (ValueError, OSError):
                    pass
                time.sleep(1)
            else:
                raise RuntimeError(f"{name} indisponible. Voir {logfile}")
            yield child
        finally:
            stop_owned(child)
            deadline = time.monotonic() + 15
            while L.port_open(port) and time.monotonic() < deadline:
                time.sleep(0.3)
            if L.port_open(port):
                log(f"Attention, le port {port} répond toujours. Aucun autre processus arrêté.")
            else:
                log(name, "arrêté, port libéré.")


def interface():
    require(sp.check_output(["git", "branch", "--show-current"], text=True).strip() == "v2-work",
            "Pour installer l'interface, aller sur v2-work.")
    patch = PATCH.encode("utf-8")
    def check(reverse=False):
        cmd = ["git", "apply", "--check"] + (["--reverse"] if reverse else []) + ["-"]
        return sp.run(cmd, input=patch, capture_output=True)
    if check(True).returncode == 0:
        log("Inspecteur V2 déjà installé.")
        return
    pre = check()
    require(pre.returncode == 0, "Aucun changement. " + pre.stderr.decode(errors="replace"))
    sp.run(["git", "apply", "-"], input=patch, check=True)
    log("Inspecteur installé dans Hud.gd et Session.gd. Aucun changement aux modèles ni aux enregistrements.")


def read_part(path):
    decisions = {}
    first = None
    last = None
    with path.open(encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            frame = json.loads(line)
            if first is None:
                first = frame
            require(frame["session"] == first["session"], "Fichier contenant plusieurs sessions")
            last = frame
            for agent, resident in frame["agents"].items():
                decision = resident.get("decision") or {}
                proof = decision.get("preuve") or {}
                if proof.get("route") and decision.get("tick") is not None:
                    decisions[(agent, decision["tick"])] = proof
    require(last and last.get("finished") and first.get("tick") == 0, "Enregistrement incomplet")
    return last, decisions


def latest():
    for path in sorted((RUNTIME / "demos").glob("*/corvale.jsonl"), reverse=True):
        try:
            last, rows = read_part(path)
        except (RuntimeError, OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            log("Fichier ignoré :", path.parent.name, exc)
            continue
        log("Partie terminée :", path.parent.name, "|", last["tick"], "h |", len(last["agents"]), "habitants")
        counts = Counter(p["route"] for p in rows.values())
        log("Décisions documentées, dédoublonnées par habitant et heure :", len(rows))
        for route in ["fast", "deliberative", "openjev_fallback"]:
            examples = [k for k,p in rows.items() if p["route"] == route]
            if examples:
                agent, tick = examples[0]
                log(f"  {route} : {counts[route]} | exemple {agent} à {tick} h (visible au pas suivant)")
            else:
                log(f"  {route} : 0")
        for agent in sorted({a for a,t in rows}):
            log(" ",agent,dict(Counter(p["route"] for (a,t),p in rows.items() if a == agent)))
        return path
    raise RuntimeError("Aucune partie complète trouvée dans fg-runtime-v2/demos.")


def replay():
    recording = latest()
    env = L.envlocal()
    env.update(FIEVRE_PYTHON=sys.executable, FIEVRE_PROJET=str(ROOT), FIEVRE_API_URL="http://127.0.0.1:8765")
    folder = RUNTIME / "rejeux" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    with gateway(folder, env, recording):
        log("Godot : Se connecter à une passerelle, puis Se connecter. Espace pour lire.")
        sp.run([str(RUNTIME/L.GODOT), "--path", str(ROOT/"apps/godot")], cwd=ROOT, env=env, check=True)


def gemma():
    cmd = [str(RUNTIME / L.RUNNER), "-m", str(RUNTIME / L.GEMMA), "--host", "127.0.0.1",
           "--port", "18901", "-c", "2048", "-np", "1", "-ngl", "0", "-t", "6"]
    return managed("Gemma", cmd, (RUNTIME / L.RUNNER).parent, 18901, L.envlocal())


def openjev(batch, port=8791):
    cmd = [str(WORK / "openjev-venv/Scripts/python.exe"), "-B", "-m", "jev.server",
           "--checkpoint", str(WORK / "openjev-checkpoint-local"), "--device", "cuda:0",
           "--max-length", "4096", "--batch-size", str(batch), "--no-prefix-cache",
           "--host", "127.0.0.1", "--port", str(port)]
    return managed("OpenJEV", cmd, WORK / "openjev-src", port, L.envlocal())


async def capture():
    # Utiliser les adaptateurs du projet, puis rejouer exactement les mêmes octets.
    from backend.api.app import decider
    m = module("mesurer-corvale-v2", "b6451d90982ee61f557d436efb5cb512e2861d55b262a338abc878d5bdeb36de")
    payloads = []
    active = True

    def collect(event, args):
        if active and event == "urllib.Request" and args[0] == URL and args[1]:
            payloads.append(bytes(args[1]))

    sys.addaudithook(m.observe)
    sys.addaudithook(collect)
    provider, _ = decider({"model": "open-jev", "llm": "gemma3-1b"})
    await m.simulation(provider, False)
    await m.simulation(provider, True)
    active = False
    require(len(m.ROWS) == 3 and all(row["conforme"] for row in m.ROWS),
            "Un scénario n'a pas suivi le parcours demandé. Lot 1 conservé.")
    require(len(payloads) == 3, "Nombre de requêtes inattendu.")
    full = json.loads(payloads[1])
    require(set(full["questions"]) == {"action", "croyance", "prevenir", "aller"},
            "Contexte social incomplet.")
    require(set(json.loads(payloads[2])["questions"]) == {"proposal"}, "Classement absent.")
    same_state = dict(full, questions={"action": full["questions"]["action"]})
    only = json.dumps(same_state, ensure_ascii=False).encode()
    return {"complet": payloads[1], "action": only, "classement": payloads[2]}


def send(raw, port=8791):
    req = Request(f"http://127.0.0.1:{port}/v1/systemone", raw, {"Content-Type": "application/json"})
    start = time.perf_counter()
    with HTTP.open(req, timeout=45) as response:
        data = json.load(response)
    duration = 1000 * (time.perf_counter() - start)
    questions = json.loads(raw)["questions"]
    require(set(data["answers"]) == set(questions), "Réponse partielle.")
    choices, scores = {}, {}
    for key, spec in questions.items():
        answer = data["answers"][key]
        probs = answer["probabilities"]
        require(answer.get("type") == "choice" and set(probs) == set(spec["criteria"])
                and all(math.isfinite(p) and 0 <= p <= 1 for p in probs.values())
                and abs(sum(probs.values()) - 1) < 1e-6, "Scores invalides.")
        best = min(probs, key=lambda k: (-probs[k], k))
        require(probs.get(answer["choice"]) == probs[best], "Score maximal non sélectionné.")
        if key == "proposal":
            require(best == answer["choice"], "Classement ambigu.")
        choices[key] = best
        scores[key] = probs
    return {"ms": round(duration, 3), "choix": choices, "scores": scores}


def series(batch, payloads, repetitions=3, port=8791):
    log(f"Lot {batch} | préchauffage exclu des médianes")
    for key in MODE:
        send(payloads[key], port)
    rows = {k: [] for k in MODE}
    for i in range(repetitions):
        for key in MODE[i % 3:] + MODE[:i % 3]:
            rows[key].append(send(payloads[key], port))
        log(f"Lot {batch} | série {i+1}/{repetitions} terminée")
    for k in MODE:
        log(f"  {k:12} médiane {median(r['ms'] for r in rows[k])/1000:.3f} s |", rows[k][0]["choix"])
    return rows


def evaluate(before, after):
    med = lambda rows, k: median(r["ms"] for r in rows[k])
    identical = all(r["choix"] == before[k][0]["choix"]
                    for k in MODE for r in before[k] + after[k])
    same_action = all(r["choix"]["action"] == before["complet"][0]["choix"]["action"]
                      for k in ("complet", "action") for r in before[k] + after[k])
    max_delta = max(abs(value - before[k][0]["scores"][q][candidate])
                    for k in MODE for r in before[k] + after[k]
                    for q, probs in r["scores"].items() for candidate, value in probs.items())
    # Éviter de choisir un autre réglage pour un écart de quelques millisecondes.
    faster = (med(after, "complet") <= 0.90 * med(before, "complet")
              and med(after, "classement") <= 1.10 * med(before, "classement"))
    return dict(choix_stables=identical, action_identique_a_etat_constant=same_action,
                ecart_max_scores=max_delta, lot=4 if identical and same_action and faster else 1,
                gain_complet_pct=round(100 * (1 - med(after,"complet") / med(before,"complet")), 2))


def compare():
    result = {"lot": 1, "date": datetime.now().astimezone().isoformat(),
              "protocole": "Trois mesures après préchauffage. Rejeu des requêtes OpenJEV, temps Gemma exclu."}
    try:
        with gemma():
            with openjev(1):
                log("Préparation des scénarios de Corvale. Les temps de préparation sont exclus.")
                inputs = asyncio.run(capture())
                result["empreintes"] = {k: hashlib.sha256(v).hexdigest() for k,v in inputs.items()}
                result["lot1"] = series(1, inputs)
            require(not L.port_open(8791), "Le lot 1 semble encore actif. Arrêt pour éviter deux modèles en VRAM.")
            with openjev(4, 8792):
                result["lot4"] = series(4, inputs, port=8792)
        result.update(evaluate(result["lot1"],result["lot4"]))
        log("Choix stables sur les essais :", result["choix_stables"])
        log("Même action à état constant :", result["action_identique_a_etat_constant"])
        log("Variation maximale d'un score :", round(result["ecart_max_scores"], 6))
        log(f"Réduction du temps OpenJEV sur les quatre questions : {result['gain_complet_pct']:.1f} %")
    except BaseException as exc:
        result["erreur"] = repr(exc)
        result["lot"] = 1
        raise
    finally:
        OUT.mkdir(exist_ok=True)
        path = OUT / datetime.now().strftime("lots-%Y%m%d-%H%M%S-%f.json")
        with path.open("x", encoding="utf-8") as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
        log("Lot retenu pour la démo :", result["lot"])
        log("Rapport :", path)


def chosen_batch():
    reports = sorted(OUT.glob("lots-*.json"), reverse=True)
    if reports:
        try:
            last = json.loads(reports[0].read_text(encoding="utf-8"))
            if last["lot"] == 4 and not last.get("erreur") and evaluate(last["lot1"], last["lot4"])["lot"] == 4:
                return 4
        except (ValueError, TypeError, OSError, KeyError, IndexError, ZeroDivisionError):
            pass
    return 1


@contextmanager
def gateway(folder, env, recording=None):
    cmd = [sys.executable, "-B", "-m", "backend.api", "--port", "8765", "--population", "20",
           "--mode", "sync", "--seed", "4207", "--openjev", "open-jev", "--llm", "gemma3-1b",
           "--openjev-agents", "2", "--memory-db", str(folder / "memoire.sqlite3"),
           "--record", str(folder / "corvale.jsonl")]
    if recording:
        cmd = [sys.executable, "-B", "-m", "backend.api", "--port", "8765", "--replay", str(recording)]
    path = folder / "passerelle.log"
    require(not L.port_open(8765), "Port 8765 occupé.")
    with path.open("xb") as f:
        p = sp.Popen(cmd, cwd=ROOT, env=env, stdout=f, stderr=sp.STDOUT, stdin=sp.DEVNULL)
        try:
            for _ in range(100):
                if p.poll() is not None:
                    break
                try:
                    with HTTP.open("http://127.0.0.1:8765/health", timeout=1) as r:
                        state = json.load(r)
                    if "session" in state and state.get("paused") is True:
                        break
                except (ValueError, OSError):
                    pass
                time.sleep(0.5)
            else:
                raise RuntimeError("Passerelle indisponible. Voir " + str(path))
            require(p.poll() is None, "Passerelle arrêtée. Voir " + str(path))
            yield
        finally:
            stop_owned(p)


def game(batch):
    require(not L.port_open(8765), "Port 8765 occupé.")
    env = L.envlocal()
    env.update(FIEVRE_PYTHON=sys.executable, FIEVRE_PROJET=str(ROOT), FIEVRE_API_URL="http://127.0.0.1:8765")
    godot = str(RUNTIME / L.GODOT)
    project = str(ROOT / "apps/godot")
    folder = RUNTIME / "demos" / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    log("Démo | lot", batch, "| 20 habitants, 2 pilotés par OpenJEV et Gemma | graine 4207")
    log("Dossier de la démo :", folder)
    if not (ROOT / "apps/godot/.godot/global_script_class_cache.cfg").exists():
        log("Import initial des ressources Godot…")
        sp.run([godot, "--headless", "--path", project, "--import"], check=True, timeout=240, env=env)
    with gemma(), openjev(batch):
        from backend.api.app import decider
        from backend.agents.decisions import Context, current_actions
        provider, _ = decider({"model":"open-jev","llm":"gemma3-1b"})
        ctx = Context("demo", 8, 8, 8, "parent", "domicile", False, False, "maintenir")
        log("Préchauffage du réflexe…")
        proposal = asyncio.run(provider.decide(ctx, current_actions(ctx)))
        require(proposal.evidence.get("decision_route") == "fast", "Préchauffage incomplet.")
        with gateway(folder,env):
            log("Choisis « Se connecter à une passerelle », puis « Se connecter ». Espace pour reprendre.")
            sp.run([godot, "--path", project], cwd=ROOT, env=env, check=True)


def main():
    global L
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["interface", "bilan", "revoir", "comparer", "jeu"])
    parser.add_argument("--lot", type=int, choices=[1, 4])
    args = parser.parse_args()
    require((ROOT/"backend/agents/complexity.py").is_file() and (WORK/"openjev-venv/Scripts/python.exe").is_file(),
            "Exécuter depuis source-v1 après installation du runtime.")
    if args.mode == "interface":
        return interface()
    if args.mode == "bilan":
        latest()
        return
    L = module("fievre-local-v2", "fb5e69f56863af765f09420ea771d4d45ca5a09d45a443284140fc8b22ec6fd4")
    if args.mode == "revoir":
        return replay()
    require(not any(L.port_open(p) for p in ((8791, 8792, 18901) if args.mode == "comparer" else (8791, 18901))), "Ferme d'abord les anciens serveurs de modèles.")
    sys.path.insert(0,str(ROOT))
    if args.mode == "comparer":
        compare()
    else:
        game(args.lot or chosen_batch())


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
    except Exception as exc:
        log("ARRÊT |", type(exc).__name__, str(exc))
        sys.exit(1)
