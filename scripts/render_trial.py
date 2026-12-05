"""Trial renderer: renders only the ideas in data/trial_ideas.json (or the ids given on the command line)
and writes output/trial_{id}.mp4. It never uploads anything and never touches data/published_ids.json.

Usage (from the repo root or anywhere):
    python3 scripts/render_trial.py                # all trial ideas
    python3 scripts/render_trial.py 9001 9003      # only these ids
"""
import json, os, re, shutil, subprocess, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "psych_engine"
IDEAS_FILE = ROOT / "data" / "trial_ideas.json"
OUTPUT_DIR = ROOT / "output"
SPLIT = r'(?<=[.!?])(?<!\bDr\.)(?<!\bMr\.)(?<!\bMrs\.)(?<!\bvs\.)\s+'
FPS = 30


def duration(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def run(cmd, cwd):
    subprocess.run([str(c) for c in cmd], cwd=str(cwd), check=True)


def check_tools() -> bool:
    ok = True
    for tool in ("ffmpeg", "ffprobe"):
        if shutil.which(tool) is None:
            print(f"STOPPED: {tool} is missing. Install it first.")
            ok = False
    try:
        import PIL  # noqa: F401
    except Exception:
        print("STOPPED: Pillow is missing. Install it first.")
        ok = False
    try:
        import edge_tts  # noqa: F401
    except Exception:
        print("STOPPED: edge-tts is missing. Install it first.")
        ok = False
    if not (ENGINE / "engine4.py").exists():
        print(f"STOPPED: engine not found at {ENGINE}")
        ok = False
    if not (ENGINE / "assets" / "fonts" / "Poppins-Bold.ttf").exists():
        print("STOPPED: Poppins fonts are missing in psych_engine/assets/fonts")
        ok = False
    if not IDEAS_FILE.exists():
        print(f"STOPPED: {IDEAS_FILE} is missing")
        ok = False
    return ok


def render(idea: dict) -> Path:
    idea_id = idea["id"]
    baked = ENGINE / "baked" / f"{idea_id}.json"
    if not baked.exists():
        raise RuntimeError(f"no baked plan for idea {idea_id}")
    script = idea["script"].strip()
    sents = [s for s in re.split(SPLIT, script) if s.strip()]
    plan = json.loads(baked.read_text(encoding="utf-8"))
    if len(plan) != len(sents):
        raise RuntimeError(f"baked plan has {len(plan)} scenes but the script has {len(sents)} sentences")

    work = OUTPUT_DIR / f"work_{idea_id}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        (work / "assets").symlink_to(ENGINE / "assets", target_is_directory=True)
        (work / "idea.json").write_text(json.dumps(idea, ensure_ascii=False), encoding="utf-8")
        (work / "script.txt").write_text(script, encoding="utf-8")
        voice = idea.get("voice") or "en-US-JennyNeural"
        py = sys.executable

        print(f"[{idea_id}] voice {voice} (needs internet)")
        run([py, ENGINE / "make_audio.py", "script.txt", voice], work)
        (work / "mapper.log").write_text("")
        run([py, ENGINE / "mapper.py"], work)
        pl = json.loads((work / "plan.json").read_text(encoding="utf-8"))
        if not all(p.get("why") == "baked" for p in pl):
            raise RuntimeError("mapper did not use the baked plan")
        run([py, ENGINE / "sfx_gen.py"], work)
        dur = json.loads((work / "timing.json").read_text())["duration"]
        print(f"[{idea_id}] {dur:.1f}s of audio, building the bed")
        run([py, ENGINE / "bed.py", dur], work)

        n = int(dur * FPS)
        workers = max(1, min(4, os.cpu_count() or 1))
        step = -(-n // workers)
        print(f"[{idea_id}] {n} frames with {workers} workers")
        procs = [subprocess.Popen([py, str(ENGINE / "engine4.py"), "out.mp4", str(a), str(min(n, a + step))],
                                  cwd=str(work)) for a in range(0, n, step)]
        if any(p.wait() != 0 for p in procs):
            raise RuntimeError("a frame worker failed")
        run([py, ENGINE / "engine4.py", "out.mp4"], work)

        res = work / "out.mp4"
        d = duration(res) if res.exists() else 0
        if not res.exists() or res.stat().st_size < 200_000 or d < 5:
            raise RuntimeError(f"bad render (size {res.stat().st_size if res.exists() else 0}, duration {d})")
        out_mp4 = OUTPUT_DIR / f"trial_{idea_id}.mp4"
        shutil.move(str(res), str(out_mp4))
        print(f"DONE {idea_id} -> {out_mp4.name}  {d:.1f}s  {out_mp4.stat().st_size // 1024} KB")
        return out_mp4
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main() -> None:
    if not check_tools():
        sys.exit(1)
    ideas = json.loads(IDEAS_FILE.read_text(encoding="utf-8"))
    wanted = [int(a) for a in sys.argv[1:] if a.strip().isdigit()]
    if wanted:
        ideas = [i for i in ideas if i["id"] in wanted]
        if not ideas:
            print(f"STOPPED: none of {wanted} are in {IDEAS_FILE.name}")
            sys.exit(1)
    OUTPUT_DIR.mkdir(exist_ok=True)
    print(f"Rendering {len(ideas)} trial video(s): {[i['id'] for i in ideas]}")
    done, failed = [], []
    for idea in ideas:
        try:
            done.append(render(idea))
        except Exception as e:
            print(f"FAILED {idea['id']}: {e}")
            failed.append(idea["id"])
    print(f"\nFinished {len(done)} of {len(ideas)}.")
    for p in done:
        print(f"  {p.name}  {p.stat().st_size // 1024} KB")
    if failed:
        print(f"FAILED ids: {failed}")
        sys.exit(1)
    print("ALL DONE")


if __name__ == "__main__":
    main()
