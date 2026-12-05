"""Adapter: new baked-plan engine (psych_engine/) with automatic fallback to the old renderer.
Contract with the rest of the workflow (unchanged):
  reads   data/ideas.json, output/idea_{id}.mp3, output/idea_{id}.srt   (from generate_audio.py)
  writes  output/idea_{id}.mp4                                          (read by upload_youtube.py)
"""
import json, os, re, shutil, subprocess, sys, traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENGINE = ROOT / "psych_engine"
IDEAS_FILE = ROOT / "data" / "ideas.json"
OUTPUT_DIR = ROOT / "output"
SPLIT = r'(?<=[.!?])(?<!\bDr\.)(?<!\bMr\.)(?<!\bMrs\.)(?<!\bvs\.)\s+'
sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from generate_audio import VOICES  # same voice rotation the workflow already uses
except Exception:
    VOICES = ["en-US-ChristopherNeural", "en-US-AriaNeural", "en-GB-RyanNeural",
              "en-US-GuyNeural", "en-US-JennyNeural", "en-GB-SoniaNeural"]


def duration(p: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    return float(r.stdout.strip() or 0)


def run(cmd, cwd):
    subprocess.run([str(c) for c in cmd], cwd=str(cwd), check=True)


def new_engine(idea: dict, out_mp4: Path) -> None:
    idea_id = idea["id"]
    baked = ENGINE / "baked" / f"{idea_id}.json"
    script = idea["script"].strip()
    sents = [s for s in re.split(SPLIT, script) if s.strip()]
    plan = idea.get("plan") if isinstance(idea.get("plan"), list) else None
    if plan is not None and len(plan) != len(sents):
        plan = None
    if plan is None and baked.exists():
        plan = json.loads(baked.read_text(encoding="utf-8"))
        if len(plan) != len(sents):
            raise RuntimeError(f"baked plan has {len(plan)} lines, script has {len(sents)}")
    # scene plan: from the idea (generated runs), else the baked plan, else mapper.py keyword plan
    work = OUTPUT_DIR / f"work_{idea_id}"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    try:
        fonts = ENGINE / "assets" / "fonts"
        if not (fonts / "Poppins-Bold.ttf").exists():
            subprocess.run([sys.executable, str(ENGINE / "fetch_assets.py")], cwd=str(ENGINE), check=False)
        (work / "assets").symlink_to(ENGINE / "assets", target_is_directory=True)
        (work / "idea.json").write_text(json.dumps(idea, ensure_ascii=False), encoding="utf-8")
        (work / "script.txt").write_text(script, encoding="utf-8")
        voice = VOICES[idea_id % len(VOICES)]
        py = sys.executable
        run([py, ENGINE / "make_audio.py", "script.txt", voice], work)
        if plan is not None:
            (work / "plan.json").write_text(json.dumps(plan, ensure_ascii=False, indent=1), encoding="utf-8")
        else:
            (work / "mapper.log").write_text("")
            run([py, ENGINE / "mapper.py"], work)
        pl = json.loads((work / "plan.json").read_text(encoding="utf-8"))
        if len(pl) != len(sents):
            raise RuntimeError(f"plan has {len(pl)} scenes for {len(sents)} sentences")
        run([py, ENGINE / "sfx_gen.py"], work)
        dur = json.loads((work / "timing.json").read_text())["duration"]
        run([py, ENGINE / "bed.py", dur], work)
        n = int(dur * 30)
        workers = max(1, min(4, os.cpu_count() or 1))
        step = -(-n // workers)
        procs = [subprocess.Popen([py, str(ENGINE / "engine4.py"), "out.mp4", str(a), str(min(n, a + step))], cwd=str(work))
                 for a in range(0, n, step)]
        if any(p.wait() != 0 for p in procs):
            raise RuntimeError("a frame worker failed")
        run([py, ENGINE / "engine4.py", "out.mp4"], work)  # renders any missing frame, then muxes
        res = work / "out.mp4"
        d = duration(res)
        if not res.exists() or res.stat().st_size < 200_000 or d < 5:
            raise RuntimeError(f"bad render (size/duration {d})")
        shutil.move(str(res), str(out_mp4))
    finally:
        shutil.rmtree(work, ignore_errors=True)


def old_engine(idea: dict) -> None:
    import build_video_old  # old stickman renderer, patched to the idea_{id} file names
    build_video_old.build_short_video(idea)


def main() -> None:
    ideas = json.loads(IDEAS_FILE.read_text(encoding="utf-8"))
    for idea in ideas:
        idea_id = idea.get("id", 1)
        out_mp4 = OUTPUT_DIR / f"idea_{idea_id}.mp4"
        try:
            new_engine(idea, out_mp4)
            print(f"Saved video (new engine): {out_mp4}")
            continue
        except Exception as e:
            print(f"New engine failed for idea {idea_id}: {e}")
            traceback.print_exc()
            if out_mp4.exists():
                out_mp4.unlink()
        print("Falling back to the old renderer.")
        old_engine(idea)
        if not out_mp4.exists():
            print(f"ERROR: no video produced for idea {idea_id}")
            sys.exit(1)
        print(f"Saved video (old renderer): {out_mp4}")


if __name__ == "__main__":
    main()
