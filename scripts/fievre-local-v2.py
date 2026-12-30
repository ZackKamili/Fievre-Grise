"""Déploiement sélectif de la distribution personnelle fievre-usb.zip sous Windows.

Depuis source-v1, python -B .../fievre-local-v2.py installer [chemin du ZIP]
puis tester, ou serveurs pour laisser les deux services ouverts jusqu'à Ctrl+C.
Le mode installer ne lance aucun programme de l'archive. Les modes tester et
serveurs exécutent le code local, à réserver à une archive de confiance.
"""

import argparse
from collections import Counter
from contextlib import contextmanager, ExitStack
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import re
import shutil
import socket
import stat
import subprocess as sp
import sys
import tempfile
import time
from urllib.request import build_opener, ProxyHandler
from urllib.error import HTTPError, URLError
from zipfile import ZipFile

ROOT = Path.cwd().resolve()
DEST = ROOT.parent / "fg-runtime-v2"
GIB = 1024 ** 3
GODOT = "godot/Godot_v4.4.1-stable_win64.exe"
GEMMA = "work/m00-models/gemma3-1b.gguf"
DIGEST = "2f8c3d137f2496dcb4019e17a50f2974b89c1be1a742db3c80cc86f91cafeeef"
MODEL = "work/openjev-checkpoint-local/model.json"
SITES = "work/openjev-venv/Lib/site-packages/"
PREFIX = "fievre-usb/"
RUNNER = "work/llamacpp-cuda/llama-server.exe"
NEEDED = (
    GODOT, GEMMA, MODEL, RUNNER, "work/openjev-src/jev/server.py",
    "work/openjev-qwen-base/config.json", "work/openjev-checkpoint-local/head.pt",
    "work/openjev-checkpoint-local/temperature.json",
    "work/openjev-checkpoint-local/adapter/adapter_model.safetensors",
    "work/openjev-checkpoint-local/adapter/adapter_config.json",
    SITES + "torch/__init__.py", SITES + "transformers/__init__.py", SITES + "peft/__init__.py",
)
MARK = "installation-v2.json"


def say(*args):
    print(*args, flush=True)


def demand(ok, msg):
    if not ok:
        raise RuntimeError(msg)


def longpath(p):
    if os.name == "nt" and str(p).startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + str(p)[2:])
    if os.name == "nt":
        return Path("\\\\?\\" + str(p))
    return p


def choose():
    try:
        import tkinter as tk
        from tkinter import filedialog
        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
            value = filedialog.askopenfilename(parent=root, title="Choisir fievre-usb.zip",
                                               filetypes=[("ZIP", "*.zip")])
        finally:
            root.destroy()
    except Exception:
        value = input("Chemin complet de fievre-usb.zip : ").strip().strip('"')
    demand(value, "Sélection annulée.")
    return Path(value)


def selected(rel):
    if rel in (GODOT, GODOT.replace(".exe", "_console.exe"), GEMMA):
        return True
    return rel.startswith((
        "work/llamacpp-cuda/", "work/openjev-src/jev/", "work/openjev-src/third_party/",
        "work/openjev-checkpoint-local/", "work/openjev-qwen-base/", SITES,
    )) and "__pycache__" not in rel.split("/") and not rel.endswith((".pyc", ".pyo"))


def plan(z):
    result, seen, tags = [], set(), Counter()
    config = ""
    total = 0
    for info in z.infolist():
        f = info.filename.replace(chr(92), "/")
        if info.is_dir() or not f.startswith(PREFIX):
            continue
        rel = f[len(PREFIX):]
        if rel == "work/openjev-venv/pyvenv.cfg":
            demand(info.file_size < 65536, "pyvenv.cfg anormal.")
            config = z.read(info).decode("utf-8-sig", "replace")
        if rel.lower().startswith(SITES.lower()):
            rel = SITES + rel[len(SITES):]
        if not selected(rel):
            continue
        for part in rel.split("/"):
            demand(part and not part.endswith((" ", ".")) and not PureWindowsPath(part).is_reserved()
                   and not any(c in '<>:"|?*' or ord(c) < 32 for c in part),
                   f"Chemin ZIP refusé : {rel}")
        demand(not stat.S_ISLNK(info.external_attr >> 16) and not (info.external_attr & 1024),
               "Lien refusé : " + rel)
        demand(not (info.flag_bits & 1), "Fichier chiffré : " + rel)
        demand(rel.casefold() not in seen, "Entrée en double : " + rel)
        seen.add(rel.casefold())
        if rel.startswith(SITES):
            m = re.search(r"\.cp(3\d{1,2}t?)-win_amd64\.pyd$", rel, re.I)
            if m:
                tags[m[1]] += 1
        total += info.file_size
        result.append((rel, info))
    demand(0 < total < 15 * GIB and len(result) < 60000, "Taille ou nombre de fichiers inattendu.")
    names = {name for name, _ in result}
    missing = sorted(set(NEEDED) - names)
    demand(not missing, "Fichiers absents : " + ", ".join(missing))
    demand(any(n.startswith("work/openjev-qwen-base/") and n.endswith(".safetensors") for n in names),
           "Poids Qwen absents.")
    match = re.search(r"(?mi)^version(?:_info)?\s*=\s*3\.(\d+)", config)
    abi = "3" + match[1] if match else None
    if tags:
        demand(len(tags) == 1, f"Plusieurs versions natives de Python : {dict(tags)}")
        native = next(iter(tags))
        demand(not abi or abi == native, f"Versions Python incohérentes : {abi} et {native}.")
        abi = native
    demand(abi and re.fullmatch(r"3(10|11|12|13|14)", abi), f"Version Python non reconnue : {abi}.")
    return sorted(result), total, "3." + abi[1:]


def install(archive, dest, expected=DIGEST):
    demand(not os.path.lexists(dest), f"Dossier déjà présent : {dest}. Aucun écrasement.")
    with ZipFile(archive) as z:
        entries, total, version = plan(z)
        free = shutil.disk_usage(dest.parent).free
        say(f"OpenJEV : Python {version} x64 | {len(entries)} fichiers | {total/GIB:.2f} Gio à extraire")
        say(f"Destination : {dest} | espace libre actuel : {free/GIB:.1f} Gio")
        demand(free > total + 2*GIB, "Espace insuffisant en conservant 2 Gio de marge.")
        tmp = Path(tempfile.mkdtemp(prefix="fg-stage-", dir=dest.parent))
        try:
            done = 0
            step = 512 * 1024**2
            milestone = step
            for rel, info in entries:
                target = longpath(tmp / rel)
                target.parent.mkdir(parents=True, exist_ok=True)
                sha = hashlib.sha256() if rel == GEMMA else None
                with z.open(info) as src, target.open("xb") as out:
                    while block := src.read(4 * 1024 * 1024):
                        out.write(block)
                        if sha:
                            sha.update(block)
                        done += len(block)
                        if done >= milestone:
                            say(f"  {done / total:.0%} | {rel.split('/')[1]}")
                            milestone += step
                    demand(out.tell() == info.file_size, f"Taille incorrecte : {rel}")
                if sha:
                    demand(sha.hexdigest() == expected, "Empreinte SHA-256 de Gemma différente de gpu.yaml.")
                    say("Gemma 3 1B : SHA-256 conforme.")
            weights = tmp / "work/openjev-qwen-base"
            index = weights / "model.safetensors.index.json"
            if index.exists():
                files = set(json.loads(index.read_text(encoding="utf-8-sig"))["weight_map"].values())
                demand(files and files <= {p.name for p in weights.glob("*.safetensors")},
                       "Une partie des poids est absente de la base Qwen.")
            else:
                demand((weights / "model.safetensors").is_file(), "Index Qwen absent.")
            path = tmp / MODEL
            cfg = json.loads(path.read_text(encoding="utf-8-sig"))
            demand({"model_id", "revision", "lora_rank", "max_length"} <= cfg.keys(),
                   "Format model.json inattendu.")
            cfg["model_id"] = (dest / "work/openjev-qwen-base").as_posix()
            path.write_text(json.dumps(cfg, ensure_ascii=True, indent=2) + "\n", encoding="utf-8")
            (tmp / MARK).write_text(json.dumps({"python": version, "taille": total}), encoding="utf-8")
            demand(not os.path.lexists(dest), "La destination vient d'être créée. Arrêt.")
            tmp.rename(dest)
        finally:
            if tmp.exists():
                shutil.rmtree(longpath(tmp))
    say("EXTRACTION OK | ZIP intact | Python OpenJEV à initialiser avec la commande tester.")
    say(f"Espace restant : {shutil.disk_usage(dest.parent).free / GIB:.1f} Gio")


def envlocal():
    env = os.environ.copy()
    for key in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "JEV_DEVICE_MAP"):
        env.pop(key, None)
    env.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", PYTHONNOUSERSITE="1",
               PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", HF_HUB_DISABLE_TELEMETRY="1",
               FIEVRE_OPENJEV=str(DEST / "work"), FIEVRE_GODOT=str(DEST / GODOT))
    return env


def interpreter(version, env):
    py = DEST / "work/openjev-venv/Scripts/python.exe"
    base = [sys._base_executable] if version == f"{sys.version_info.major}.{sys.version_info.minor}" else ["py", "-" + version]
    check = ("import struct,sys; print('%s.%s' % sys.version_info[:2],struct.calcsize('P')*8)")
    def valid(cmd):
        try:
            proc = sp.run([*cmd, "-I", "-S", "-c", check], capture_output=True, text=True, env=env, timeout=20)
            return proc.returncode == 0 and proc.stdout.strip() == version + " 64"
        except OSError:
            return False
    if not py.exists():
        demand(valid(base), f"Python {version} x64 requis pour les paquets OpenJEV. Vérifie py -0p. Garde le dossier extrait.")
        sp.run([*base, "-I", "-m", "venv", "--without-pip", str(py.parent.parent)], env=env, check=True)
    demand(valid([str(py)]), "Python dédié OpenJEV non utilisable.")
    return str(py)


def port_open(port):
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            return True
    except OSError:
        return False


@contextmanager
def service(name, cmd, cwd, port, env):
    demand(not port_open(port), f"Port {port} occupé. Aucun processus existant ne sera arrêté.")
    log = DEST / (name + "-" + str(time.time_ns()) + ".log")
    say(f"Démarrage {name} sur 127.0.0.1:{port} | journal : {log.name}")
    client = build_opener(ProxyHandler({}))
    with log.open("xb") as f:
        proc = sp.Popen(cmd, cwd=cwd, env=env, stdout=f, stderr=sp.STDOUT, stdin=sp.DEVNULL)
        try:
            deadline = time.monotonic() + 240
            while time.monotonic() < deadline and proc.poll() is None:
                try:
                    with client.open(f"http://127.0.0.1:{port}/health", timeout=2) as response:
                        data = json.load(response)
                    if data.get("status") in ("ok", "ready") and proc.poll() is None:
                        say(name, "prêt")
                        break
                except (HTTPError, URLError, OSError, ValueError):
                    pass
                time.sleep(1)
            else:
                raise RuntimeError(f"{name} indisponible (code {proc.poll()}).")
            yield proc
        except Exception:
            if proc.poll() is not None or not port_open(port):
                with log.open("rb") as inp:
                    inp.seek(max(0, log.stat().st_size - 2200))
                    say(inp.read().decode("utf-8", "replace"))
            raise
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except sp.TimeoutExpired:
                    proc.kill()
                    proc.wait()
            say(name, "arrêté")


def run(mode):
    demand((DEST / MARK).is_file(), "Lance d'abord installer depuis source-v1.")
    env = envlocal()
    work = DEST / "work"
    src = work / "openjev-src"
    version = json.loads((DEST / MARK).read_text(encoding="utf-8"))["python"]
    py = interpreter(version, env)
    console = DEST / GODOT.replace(".exe", "_console.exe")
    godot = console if console.is_file() else DEST / GODOT
    say("Godot :")
    sp.run([str(godot), "--version"], env=env, cwd=DEST, check=True, timeout=30)
    say("Vérification des dépendances et de CUDA…")
    code = ("import torch, transformers, peft, jev.server; "
            "print('PyTorch', torch.__version__, 'CUDA',torch.version.cuda, 'Transformers',transformers.__version__); "
            "print(torch.cuda.get_device_name(0)); print('Test CUDA', torch.ones(1,device='cuda').item())")
    sp.run([py, "-B", "-c", code], env=env, cwd=src, check=True, timeout=180)
    jev = [py, "-B", "-m", "jev.server", "--checkpoint", str(work / "openjev-checkpoint-local"),
           "--device", "cuda:0", "--max-length", "4096", "--batch-size", "1",
           "--no-prefix-cache", "--host", "127.0.0.1", "--port", "8791"]
    llama = [str(DEST / RUNNER), "-m", str(DEST / GEMMA), "--host", "127.0.0.1", "--port", "18901",
             "-c", "2048", "-np", "1", "-ngl", "0", "-t", "6"]
    with ExitStack() as stack:
        a = stack.enter_context(service("OpenJEV", jev, src, 8791, env))
        if mode == "tester":
            probe(False)
        b = stack.enter_context(service("Gemma", llama, (DEST / RUNNER).parent, 18901, env))
        if mode == "tester":
            probe(True)
            say("TEST OK | Les deux chemins ont répondu aux scénarios de contrôle.")
        else:
            say("Serveurs disponibles. Ctrl+C pour arrêter ces deux processus.")
            while a.poll() is None and b.poll() is None:
                time.sleep(1)
            raise RuntimeError("Un serveur s'est arrêté.")


def probe(complex_case):
    import asyncio
    from urllib.parse import urlsplit
    sys.path.insert(0, str(ROOT))
    from backend.agents.chat_model import ChatDecision
    from backend.agents.combined import CombinedDecision
    from backend.agents.decisions import Context, current_actions, ActionValidator
    from backend.agents.openjev_adapter import OpenJEV

    calls = Counter()
    def count(event, data):
        if event == "urllib.Request":
            dest = urlsplit(data[0])
            if dest.hostname == "127.0.0.1":
                calls[dest.port, dest.path] += 1
    sys.addaudithook(count)
    facts = ("Message de voisin_1 à 7 h : « Je me méfie du puits. »",
             "Message de voisin_2 à 7 h : « Restons prudents. »",
             "Ma dernière décision (6 h) : maintenir.")
    memories = ("J'ai échangé avec mes voisins.", "Je suis chez moi.", "J'ai lu les deux messages.")
    ctx = Context("demo", 8, 8, 8, "parent", "domicile", False, False, "maintenir",
                  facts=facts if complex_case else (), memories=memories if complex_case else ())
    engine = CombinedDecision(OpenJEV("open-jev", 8791), ChatDecision("gemma3-1b", 18901))
    allowed = current_actions(ctx)
    expected = "deliberative" if complex_case else "fast"
    say("Scénario", expected)
    start = time.monotonic()
    result = asyncio.run(engine.decide(ctx, allowed))
    elapsed = time.monotonic() - start
    action = ActionValidator().validate(result, ctx, allowed, ctx)
    evidence = result.evidence
    route = evidence.get("decision_route")
    n = calls[18901, "/completion"]
    oj = calls[8791, "/v1/systemone"]
    requests = sum(num for (port, _), num in calls.items() if port == 18901)
    say(f"Route={route} | action={action} | OpenJEV={oj} | requêtes LLM={requests} | générations={n} | {elapsed:.2f} s")
    demand(route == expected, "Route inattendue : " + str(evidence.get("fallback_reason", route)))
    demand(evidence.get("llm_called") is complex_case and oj == 1 and n == int(complex_case),
           "Nombre d'appels inattendu.")
    if not complex_case:
        demand(requests == 0, "Un appel au LLM a eu lieu en mode réflexe.")
        return
    props = evidence.get("proposals", [])
    chosen = evidence.get("selected_proposal_id")
    say("Propositions :", [p["action"] for p in props], "| choix :", chosen, "| scores :", evidence.get("proposal_scores"))
    demand(len(props) == 3 and {p["id"] for p in props} == {"P1", "P2", "P3"} and
           any(p["id"] == chosen and p["action"] == str(action) for p in props), "Choix incohérent.")
    if len({p["action"] for p in props}) != 3:
        say("Attention : certaines propositions partagent la même action.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("installer", "tester", "serveurs"))
    parser.add_argument("archive", nargs="?", type=Path)
    args = parser.parse_args()
    demand(os.name == "nt", "Utiliser la machine Windows du projet.")
    demand((ROOT / "backend/agents/complexity.py").is_file() and (ROOT / "configs/models/gpu.yaml").is_file(),
           "Lance cet outil depuis source-v1 avec la V2 installée.")
    if args.mode == "installer":
        if (DEST / MARK).is_file():
            say("Extraction déjà faite. Utilise tester.", DEST)
            return
        install(args.archive or choose(), DEST)
    else:
        run(args.mode)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        say("Interrompu.")
        sys.exit(130)
    except Exception as error:
        say(f"ARRÊT | {type(error).__name__} : {error}")
        sys.exit(1)
