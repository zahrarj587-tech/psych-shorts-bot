"""Photo renderer: graded photo + headline + word-synced captions. timing.json + plan.json -> out.mp4."""
import hashlib, io, json, os, re, subprocess, sys, urllib.parse, urllib.request
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageFilter

W, H, FPS, XF, Z = 1080, 1920, 30, 0.45, 1.06
FD = Path("assets/fonts")
GOLD, WHITE, GREY, DARK = (233, 168, 58, 255), (247, 249, 252, 255), (200, 208, 220, 190), (4, 7, 14)
def fnt(n, s): return ImageFont.truetype(str(FD / n), s)
T = json.load(open("timing.json")); S = T["sentences"]; TOTAL = T["duration"]
try: PLAN = json.load(open("plan.json"))
except Exception: PLAN = []

Q = {"phone": "hand holding phone dark", "speech": "two people talking silhouette", "crowd": "crowd of people city night",
     "network": "people silhouette night street", "couple": "couple silhouette window", "door": "open doorway dark hallway",
     "mask": "portrait face shadow", "pulse": "bokeh light dark", "ripple": "water ripple dark", "sprout": "small plant growing",
     "curve": "winding road aerial", "bars": "staircase light shadow", "bars_down": "stairs going down shadow",
     "wall": "concrete wall dark", "lock": "old padlock chain", "key": "old key wood", "funnel": "narrow corridor light",
     "loop": "spiral staircase", "target": "archery target", "battery": "phone low battery hand", "hourglass": "hourglass sand",
     "brain": "neuron microscope", "price": "coins money dark", "steps": "stone steps upward", "shield": "man standing silhouette",
     "paths": "fork forest path", "versus": "two roads diverging", "stack": "stacked stones", "grid": "tiled wall pattern",
     "dial": "clock face close up", "timepass": "clock hands long exposure"}
STOP = set("a an the and or but if so to of in on at for with you your we our is are was be it its this that these those do does not dont can will just than then they them he she his her as by from into out up more most very really even also have has had how what why when who which there their about over i my me".split())

def get(url, headers=None, timeout=40):
    r = urllib.request.Request(url, headers=headers or {"User-Agent": "psych-shorts/1.0 (photo renderer)"})
    return urllib.request.urlopen(r, timeout=timeout).read()

def pexels(q):
    k = os.environ.get("PEXELS_API_KEY", "").strip()
    if not k: return []
    u = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode({"query": q, "orientation": "portrait", "per_page": 10})
    return [p["src"]["large2x"] for p in json.loads(get(u, {"Authorization": k})).get("photos", [])]

def openverse(q):
    u = "https://api.openverse.org/v1/images/?" + urllib.parse.urlencode({"q": q, "page_size": 10, "license_type": "commercial"})
    return [r["url"] for r in json.loads(get(u)).get("results", [])]

def photo(i, q):
    seed = int(hashlib.md5(q.encode()).hexdigest()[:6], 16)
    for fn in (pexels, openverse):
        try: urls = fn(q)
        except Exception as e: print("source failed", fn.__name__, e); urls = []
        urls = urls[seed % len(urls):] + urls[:seed % len(urls)] if urls else []
        for u in urls:
            try:
                b = get(u, timeout=45)
                if len(b) < 40000: continue
                im = Image.open(io.BytesIO(b)).convert("RGB")
                if im.width < 600: continue
                im.save("img%d.jpg" % i, quality=95); return True
            except Exception: continue
    return False

def cover(im, zoom=1.0):
    w, h = im.size; s = max(W / w, H / h) * zoom
    im = im.resize((int(w * s + .5), int(h * s + .5)), Image.LANCZOS); w, h = im.size
    x = (w - W) // 2; return im.crop((x, (h - H) // 2, x + W, (h - H) // 2 + H))

def grade(src, out):
    if src: im = cover(Image.open(src).convert("RGB"))
    else:
        im = Image.new("RGB", (W, H), DARK); d = ImageDraw.Draw(im)
        for y in range(H): d.line([(0, y), (W, y)], fill=(6 + y // 60, 8 + y // 70, 16 + y // 50))
    im = ImageEnhance.Color(im).enhance(.6)
    im = ImageEnhance.Contrast(im).enhance(1.12)
    im = ImageEnhance.Brightness(im).enhance(.66)
    dark = Image.new("RGB", (W, H), DARK)
    v = Image.radial_gradient("L").resize((W, H)).point(lambda x: int(max(0, x - 70) * .8))
    im = Image.composite(dark, im, v)
    g = Image.linear_gradient("L").resize((W, H))
    im = Image.composite(dark, im, g.point(lambda x: int(max(0, 190 - x) * .96)))
    im = Image.composite(dark, im, g.transpose(Image.FLIP_TOP_BOTTOM).point(lambda x: int(max(0, x - 40))))
    im.save(out, quality=95)

def tw(d, t, f, tr=0): return sum(d.textlength(c, font=f) for c in t) + tr * (len(t) - 1)
def tracked(d, xy, text, f, fill, tr=0):
    x, y = xy
    for ch in text:
        d.text((x, y), ch, font=f, fill=fill); x += d.textlength(ch, font=f) + tr
def wrap(d, text, f, maxw):
    out, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw or not cur: cur = t
        else: out.append(cur); cur = w
    return out + ([cur] if cur else [])
def fit_head(d, text):
    for s in range(82, 64, -2):
        f = fnt("Poppins-ExtraBold.ttf", s)
        if d.textlength(text, font=f) <= 760: return f, [text]
    f = fnt("Poppins-ExtraBold.ttf", 70); return f, wrap(d, text, f, 760)

def headline(kicker, label):
    L = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L); top = 190
    fb = fnt("Poppins-Medium.ttf", 25); bw = tw(d, "BEHAVIOR LAB", fb, 4.5)
    tracked(d, ((W - bw) / 2, top), "BEHAVIOR LAB", fb, GREY, 4.5)
    d.line([(W / 2 - 110, top + 61), (W / 2 + 110, top + 61)], fill=GOLD, width=3)
    fk = fnt("Poppins-SemiBold.ttf", 29); kw = tw(d, kicker, fk, 7)
    tracked(d, ((W - kw) / 2, top + 100), kicker, fk, GOLD, 7)
    fh, lines = fit_head(d, label); y = top + 162
    for ln in lines:
        lw = d.textlength(ln, font=fh)
        for ox, oy in ((-2, 2), (2, 2), (2, -1), (-2, -1)): d.text(((W - lw) / 2 + ox, y + oy), ln, font=fh, fill=(0, 0, 0, 205))
        d.text(((W - lw) / 2, y), ln, font=fh, fill=WHITE); y += int(fh.size * 1.2)
    return L

def tok_times(text, words):
    tk = text.split()
    if len(words) == len(tk): return [[w[0], w[1], t] for t, w in zip(tk, words)]
    out, k = [], 0
    for w in words:
        parts = str(w[2]).split()
        if not parts: continue
        if len(parts) == 1:
            if k < len(tk): out.append([w[0], w[1], tk[k]]); k += 1
        else:
            span = w[1] - w[0]; tot = sum(len(p) for p in parts); acc = w[0]
            for p in parts:
                d = span * len(p) / tot
                if k < len(tk): out.append([acc, acc + d, tk[k]]); k += 1
                acc += d
    return out

def clauses(text, words):
    pos, starts = 0, []
    for w in words:
        i = text.lower().find(w[2].lower(), pos)
        if i < 0: i = pos
        starts.append(i); pos = i + len(w[2])
    cuts = [m.start() for m in re.finditer(r"[.,?!;:]", text)]
    out = []
    for w, i in zip(words, starts):
        k = sum(1 for c in cuts if c < i)
        while len(out) <= k: out.append([])
        out[-1].append(w)
    return [c for c in out if c]

def chunk(words, size=3):
    n = max(1, -(-len(words) // size)); k = -(-len(words) // n)
    return [words[i:i + k] for i in range(0, len(words), k)]

def caption(words, hi):
    L = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(L)
    fc = fnt("Poppins-SemiBold.ttf", 60)
    lines = wrap(d, " ".join(w[2] for w in words), fc, 820)
    y = 1500 - (len(lines) - 1) * 36
    for ln in lines:
        x = (W - d.textlength(ln, font=fc)) / 2
        for w in ln.split(" "):
            col = GOLD if w.strip(".,?!").lower() in hi else WHITE
            for ox, oy in ((-2, 2), (2, 2), (2, -1), (-2, -1)): d.text((x + ox, y + oy), w, font=fc, fill=(0, 0, 0, 210))
            d.text((x, y), w, font=fc, fill=col)
            x += d.textlength(w + " ", font=fc)
        y += 72
    return L

def dur_of(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                       capture_output=True, text=True)
    try: return float(r.stdout.strip())
    except Exception: return 0.0

def main(out):
    n = len(S)
    scenes = []
    for i, s in enumerate(S):
        pl = PLAN[i] if i < len(PLAN) else {}
        lay = pl.get("layout", "")
        q = Q.get(lay) or " ".join([w for w in re.findall(r"[a-z]+", s["text"].lower()) if w not in STOP][:4]) or "dark moody portrait"
        st = 0.0 if i == 0 else s["start"]; en = S[i + 1]["start"] if i + 1 < n else TOTAL
        scenes.append(dict(i=i, q=q, st=st, dur=max(1.2, en - st), kicker=pl.get("kicker") or "BEHAVIOR LAB",
                           label=(pl.get("label") or s["text"][:40]).upper()))
        if not os.path.exists("img%d.jpg" % i) and not photo(i, q): grade(None, "bg%d.jpg" % i)
        else: grade("img%d.jpg" % i if os.path.exists("img%d.jpg" % i) else None, "bg%d.jpg" % i)
        headline(scenes[-1]["kicker"], scenes[-1]["label"]).save("hl%d.png" % i)
    segs = []
    for i, sc in enumerate(scenes):
        want = sc["dur"] + (XF + 0.1 if i < n - 1 else 0.0)
        if os.path.exists("seg%d.mp4" % i) and abs(dur_of("seg%d.mp4" % i) - want) < 0.25:
            segs.append("seg%d.mp4" % i); print("scene %d cached" % i); continue
        extra = XF + 0.1 if i < n - 1 else 0.0
        f = max(2, int((sc["dur"] + extra) * FPS))
        step = (Z - 1.0) / max(1, int(sc["dur"] * FPS))
        z = "min(zoom+%.6f,%.2f)" % (step, Z)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-loop", "1", "-i", "bg%d.jpg" % i, "-filter_complex",
                        "[0:v]scale=1500:-1,zoompan=z='%s':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=%d:s=%dx%d:fps=%d[v]" % (z, f, W, H, FPS),
                        "-map", "[v]", "-t", "%.2f" % (sc["dur"] + extra), "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "20", "-pix_fmt", "yuv420p", "seg%d.mp4" % i], check=True)
        segs.append("seg%d.mp4" % i)
        print("scene %d/%d %s" % (i + 1, n, sc["q"]))
    cmd = ["ffmpeg", "-y", "-loglevel", "error"]
    for s in segs: cmd += ["-i", s]
    fc, cur = [], "[0:v]"
    for i in range(1, n):
        fc.append("%s[%d:v]xfade=transition=fade:duration=%.2f:offset=%.3f[x%d]" % (cur, i, XF, scenes[i]["st"], i)); cur = "[x%d]" % i
    fc.append("%sfade=t=in:st=0:d=0.4,fade=t=out:st=%.2f:d=0.6[vb]" % (cur, max(0, TOTAL - 0.6)))
    subprocess.run(cmd + ["-filter_complex", ";".join(fc), "-map", "[vb]", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "20", "-pix_fmt", "yuv420p", "-an", "-t", "%.2f" % TOTAL, "base.mp4"], check=True)
    caps = []
    for i, s in enumerate(S):
        words = tok_times(s["text"], s["words"])
        cl = clauses(s["text"], words)
        hi = set()
        for c in cl:
            cand = [w[2].strip(".,?!").lower() for w in c if w[2].strip(".,?!").lower() not in STOP and len(w[2]) > 3]
            if cand: hi.add(max(cand, key=len))
        for c in cl:
            for k in chunk(c): caps.append([k[0][0], None, k, hi])
    caps.sort(key=lambda c: c[0])
    for i, c in enumerate(caps):
        c[1] = caps[i + 1][0] - 0.01 if i + 1 < len(caps) else TOTAL
        caption(c[2], c[3]).save("cap%d.png" % i); c[2] = "cap%d.png" % i
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", "base.mp4"]
    fc, cur, idx = [], "[0:v]", 0
    for i, sc in enumerate(scenes):
        st = sc["st"] + (XF / 2 if i else 0.0); en = (scenes[i + 1]["st"] + XF / 2) if i + 1 < n else TOTAL
        cmd += ["-i", "hl%d.png" % i]; idx += 1
        fc.append("%s[%d:v]overlay=0:0:enable='between(t,%.3f,%.3f)'[h%d]" % (cur, idx, st, en, i)); cur = "[h%d]" % i
    for c in caps: cmd += ["-i", c[2]]
    for i, c in enumerate(caps):
        fc.append("%s[%d:v]overlay=0:0:enable='between(t,%.3f,%.3f)'[v%d]" % (cur, idx + 1 + i, c[0], c[1], i)); cur = "[v%d]" % i
    subprocess.run(cmd + ["-filter_complex", ";".join(fc), "-map", cur, "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "20", "-pix_fmt", "yuv420p", "-an", "video.mp4"], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", "video.mp4", "-i", "voice.mp3", "-i", "sfx.wav", "-i", "bed.wav",
                    "-filter_complex",
                    "[1]asplit[v1][v2];[3]volume=0.55,lowpass=f=2400,aecho=0.8:0.6:90|170:0.35|0.22[b0];"
                    "[b0][v2]sidechaincompress=threshold=0.02:ratio=6:attack=30:release=500[bd];[2]volume=0.20[s];"
                    "[v1][s][bd]amix=inputs=3:normalize=0:duration=longest,apad[o]",
                    "-map", "0:v", "-map", "[o]", "-t", "%.2f" % TOTAL, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                    "-movflags", "+faststart", out], check=True)
    print("done", out)

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "out.mp4")
