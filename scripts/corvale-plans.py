"""Exporter les plans vidéo du dernier rejeu complet, sans lancer de modèles."""

import argparse
import importlib.util
from datetime import datetime
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("experience", ROOT / "scripts/experience.py")
experience = importlib.util.module_from_spec(spec)
spec.loader.exec_module(experience)
studio = experience.studio


def plans(path):
    overview = {}
    day_four = {}
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.strip():
                continue
            frame = json.loads(line)
            tick = frame["tick"]
            if tick % 4 == 0:
                overview[tick] = frame
            if 80 <= tick <= 90:
                day_four[tick] = frame
    result = [
        ("01-ville", {"frames": list(overview.values()), "hold": 6, "timeline": True})
    ]
    for item in experience.examples(path):
        if item["route"] not in ("fast", "deliberative"):
            continue
        frame = item["frame"]
        focus = item["agent"]
        name = "02-reflexe" if item["route"] == "fast" else "03-deliberation"
        result.append((name, {"frames": [frame], "agent": focus, "hold": 210}))
        if item["route"] == "deliberative":
            tick = frame["agents"][focus]["decision"]["tick"]
            for actor, data in frame["agents"].items():
                decision = data.get("decision") or {}
                proof = decision.get("preuve") or {}
                if (actor != focus and decision.get("tick") == tick
                        and proof.get("verdict") == "accepte"
                        and proof.get("route") == "deliberative"):
                    other = {"frames": [frame], "agent": actor, "hold": 210}
                    result.append(("04-autre-habitant", other))
                    break
    if len(day_four) == 11:
        result.append(("05-jour-4", {"frames": list(day_four.values()), "hold": 45}))
    return result


def package(target, sources):
    with zipfile.ZipFile(target, "x", zipfile.ZIP_DEFLATED, compresslevel=4) as archive:
        for source in sources:
            archive.write(source, source.name)
    with zipfile.ZipFile(target) as archive:
        studio.require(archive.testzip() is None, "Archive illisible.")
    print(f"Archive vérifiée ({target.stat().st_size / 2**20:.1f} Mio) : {target}", flush=True)


def encoder():
    binary = shutil.which("ffmpeg")
    if binary:
        return binary
    try:
        import imageio_ffmpeg
        return imageio_ffmpeg.get_ffmpeg_exe()
    except (ImportError, OSError, RuntimeError):
        return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--leger", action="store_true", help="Rejeu et captures sans vidéo")
    parser.add_argument("--partie", help="Nom du dossier de la partie à exporter")
    args = parser.parse_args()
    studio.require(Path.cwd() == ROOT, "Lancer depuis la racine du projet.")
    studio.L = studio.module(
        "fievre-local-v2", "fb5e69f56863af765f09420ea771d4d45ca5a09d45a443284140fc8b22ec6fd4"
    )
    if args.partie:
        studio.require(Path(args.partie).name == args.partie and args.partie != "..",
                       "Indiquer le nom du dossier uniquement.")
        recording = studio.RUNTIME / "demos" / args.partie / "corvale.jsonl"
        studio.read_part(recording)
    else:
        recording = studio.latest()
    print("Rejeu retenu :", recording, flush=True)
    output = recording.parent / datetime.now().strftime("film-%H%M%S-%f")
    output.mkdir()
    godot = studio.RUNTIME / studio.L.GODOT
    captures = experience.capture(recording)
    sources = [recording]
    for name in ("rapport.json", "preuves.jsonl"):
        source = recording.parent / name
        if source.is_file():
            sources.append(source)
    if captures:
        sources.extend(sorted(captures.glob("*.png")))
    package(output / "Corvale-Leger.zip", sources)
    if args.leger:
        return
    ffmpeg = encoder()
    if not ffmpeg:
        print("FFmpeg absent. Les plans seront au format AVI.", flush=True)
    movies = []
    with tempfile.TemporaryDirectory() as tmp:
        for name, plan in plans(recording):
            source = Path(tmp) / "plan.json"
            source.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
            movie = output / (name + ".avi")
            print("Export du plan", name, flush=True)
            cmd = [
                str(godot), "--path", str(ROOT / "apps/godot"),
                "--resolution", "1600x900", "--write-movie", str(movie),
                "--fixed-fps", "30", "--disable-vsync", "res://FilmV2.tscn",
                "--", str(source),
            ]
            subprocess.run(cmd, env=studio.L.envlocal(), timeout=300, check=True)
            studio.require(movie.is_file() and movie.stat().st_size > 4096, "Vidéo absente : " + str(movie))
            if ffmpeg:
                dest = output / (name + ".mp4")
                completed = subprocess.run([
                    ffmpeg, "-hide_banner", "-loglevel", "error", "-n", "-i", str(movie),
                    "-an", "-c:v", "libx264", "-crf", "19", "-pix_fmt", "yuv420p",
                    "-movflags", "+faststart", str(dest),
                ], check=False, timeout=240)
                if completed.returncode == 0 and dest.is_file() and dest.stat().st_size > 4096:
                    movie = dest
            movies.append(movie)
            print("Plan :", movie, flush=True)
    package(output / "Corvale-Montage.zip", sources + movies)
    print("Dossier des plans :", output, flush=True)


if __name__ == "__main__":
    main()
