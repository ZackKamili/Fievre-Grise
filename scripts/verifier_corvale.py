"""Vérifier le rejeu de démonstration, sans GPU ni dépendances externes."""
import argparse
import csv
import json
import shutil
import statistics
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "docs" / "corvale"
FILE = "Corvale-4207.jsonl"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read_csv(name):
    with (DATA / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def verify():
    decisions = {}
    with zipfile.ZipFile(DATA / "Corvale-4207.zip") as archive:
        require(archive.namelist() == [FILE], "Contenu inattendu")
        require(archive.getinfo(FILE).file_size < 60_000_000, "Taille inattendue")
        with archive.open(FILE) as stream:
            hours = set()
            for line in stream:
                frame = json.loads(line)
                hours.add(frame["tick"])
                for actor, value in frame["agents"].items():
                    d = value.get("decision") or {}
                    proof = d.get("preuve") or {}
                    if proof.get("route"):
                        key = d["tick"], actor
                        require(key not in decisions or decisions[key] == proof, str(key))
                        decisions[key] = proof
    require(hours == set(range(337)) and frame["finished"], "Partie incomplète")
    rows = read_csv("decisions.csv")
    seen = set()
    durations = {"fast": [], "deliberative": []}
    for row in rows:
        key = int(row["tick"]), row["agent"]
        require(key in decisions and key not in seen, str(key))
        seen.add(key)
        p = decisions[key]
        route = p["route"]
        ms = p["latences"]["total_ms"]
        durations[route].append(ms)
        metrics = p["complexite"]
        require(p["verdict"] == row["verdict"] == "accepte", str(key))
        require(row["route"] == route and p["action"] == row["action"], str(key))
        require(row["choix"] == (p.get("proposition_retenue") or ""), str(key))
        require(int(row["score"]) == metrics["score"], str(key))
        require(int(row["seuil"]) == metrics["threshold"] == 6, str(key))
        require((metrics["score"] >= 6) == (route == "deliberative"), str(key))
        require(int(row["llm_appele"]) == int(p["llm_appele"]) == int(route == "deliberative"), str(key))
        require(round(ms, 4) == float(row["total_ms"]), str(key))
        scores = p["scores"]
        winner = max(scores, key=scores.get)
        require(winner == (row["choix"] or row["action"]), str(key))
        if row["choix"]:
            chosen = next(q for q in p["propositions"] if q["id"] == winner)
            require(chosen["action"] == p["action"], str(key))
    require(len(seen) == len(decisions) == 56, "Total des décisions")
    require(len(durations["fast"]) == 54, "Total des réflexes")
    curve = read_csv("evolution.csv")
    require(len(curve) == len(frame["curve"]) == 337, "Longueur de la courbe")
    for row, point in zip(curve, frame["curve"], strict=True):
        require(all(float(v) == point[k] for k, v in row.items()), row["tick"])
        require(sum(point[k] for k in "SEIR") == 20, row["tick"])
    for name, values in durations.items():
        print(f"{name} | {len(values)} décisions | médiane {statistics.median(values) / 1000:.3f} s")
    print("OK | 336 h | 56 décisions | 337 mesures")
    print("État final", {key: frame["curve"][-1][key] for key in "SEIR"})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--extraire", action="store_true")
    args = parser.parse_args()
    verify()
    if args.extraire:
        target = ROOT / "results" / FILE
        target.parent.mkdir(exist_ok=True)
        with zipfile.ZipFile(DATA / "Corvale-4207.zip") as archive:
            with archive.open(FILE) as src, target.open("xb") as dst:
                shutil.copyfileobj(src, dst)
        print(target)


if __name__ == "__main__":
    main()
