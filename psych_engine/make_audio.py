"""script text -> voice.mp3 + timing.json (per-sentence TTS, short pauses, real word times)."""
import asyncio, json, re, subprocess, sys, edge_tts
VOICE = sys.argv[2] if len(sys.argv) > 2 else "en-GB-SoniaNeural"
text = open(sys.argv[1]).read().strip()
sents = [s.strip() for s in re.split(r'(?<=[.!?])(?<!\bDr\.)(?<!\bMr\.)(?<!\bMrs\.)(?<!\bvs\.)\s+', text) if s.strip()]
GAP = 0.55; LEAD = 0.6
async def one(i, s):
    words = []; audio = bytearray()
    async for ch in edge_tts.Communicate(s, voice=VOICE, rate="-4%", boundary="WordBoundary").stream():
        if ch["type"] == "WordBoundary": words.append((ch["offset"]/1e7, (ch["offset"]+ch["duration"])/1e7))
        elif ch["type"] == "audio": audio.extend(ch["data"])
    open(f"seg{i}.mp3", "wb").write(bytes(audio))
    d = float(subprocess.run(["ffprobe","-v","error","-show_entries","format=duration","-of","csv=p=0",f"seg{i}.mp3"],capture_output=True,text=True).stdout)
    return words, d
async def main():
    t = LEAD; out = []
    for i, s in enumerate(sents):
        w, d = await one(i, s); tk = s.split()
        assert len(w) == len(tk), (s, len(w), len(tk))
        out.append(dict(text=s, start=round(t,3), dur=d, words=[[round(t+a,3), round(t+b,3), tk[j]] for j,(a,b) in enumerate(w)]))
        t += d + GAP + (0.35 if s.endswith("day.") or s.endswith("Effect.") else 0)
    total = round(out[-1]["start"] + out[-1]["dur"] + 1.6, 2)
    json.dump(dict(duration=total, sentences=out), open("timing.json","w"), indent=1)
    cmd = ["ffmpeg","-y","-v","error"]; fl = ""
    for i in range(len(out)): cmd += ["-i", f"seg{i}.mp3"]; fl += f"[{i}]adelay={int(out[i]['start']*1000)}|{int(out[i]['start']*1000)}[a{i}];"
    fl += "".join(f"[a{i}]" for i in range(len(out))) + f"amix=inputs={len(out)}:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=11,highpass=f=80[o]"
    subprocess.run(cmd + ["-filter_complex", fl, "-map", "[o]", "-ar", "44100", "-b:a", "192k", "voice.mp3"], check=True)
    print("duration", total, [ (o["start"], round(o["dur"],2)) for o in out])
asyncio.run(main())
