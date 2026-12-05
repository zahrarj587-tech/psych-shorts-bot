"""Procedurally synthesised sound effects (pure stdlib, no samples, so no licence issue). sfx.py timing.json -> sfx.wav"""
import json, math, random, struct, sys, wave
SR = 44100
def synth(events, dur):
    n = int(dur * SR) + SR; buf = [0.0] * n; rnd = random.Random(7)
    def add(t, samples, g):
        i0 = int(t * SR)
        for k, v in enumerate(samples):
            if i0 + k < n: buf[i0 + k] += v * g
    def pop(f0=520, f1=900, d=.14):
        m = int(d * SR); ph = 0.0; o = []
        for k in range(m):
            x = k / m; f = f0 + (f1 - f0) * min(1, x * 3); ph += 2 * math.pi * f / SR
            o.append(math.sin(ph) * math.exp(-x * 6) * min(1, k / 80))
        return o
    def tick(f=1900, d=.03):
        m = int(d * SR); o = []
        for k in range(m):
            x = k / m; o.append((math.sin(2 * math.pi * f * k / SR) * .6 + rnd.uniform(-1, 1) * .4) * math.exp(-x * 9))
        return o
    def ding(f=1320, d=.5):
        m = int(d * SR); o = []
        for k in range(m):
            x = k / m; o.append((math.sin(2 * math.pi * f * k / SR) + .45 * math.sin(2 * math.pi * f * 2.01 * k / SR)) * math.exp(-x * 7) * min(1, k / 60))
        return o
    def whoosh(d=.45):
        m = int(d * SR); o = []; lp = 0.0
        for k in range(m):
            x = k / m; a = .02 + .6 * (1 - x) * x * 2; lp += (rnd.uniform(-1, 1) - lp) * (.03 + .35 * x); o.append(lp * a * 4 * math.sin(math.pi * x))
        return o
    def chime(f=880, d=.9):
        m = int(d * SR); o = []
        for k in range(m):
            x = k / m; o.append(math.sin(2 * math.pi * f * k / SR) * math.exp(-x * 4) * min(1, k / 400))
        return o
    fn = dict(pop=lambda p: pop(*p) if p else pop(), tick=lambda p: tick(*(p or ())), ding=lambda p: ding(*(p or ())), whoosh=lambda p: whoosh(), chime=lambda p: chime(*(p or ())))
    for t, kind, g, *p in events: add(t, fn[kind](p[0] if p else None), g)
    pk = max(abs(v) for v in buf) or 1
    return [v / pk * .9 for v in buf]
def events(T):
    S = T["sentences"]; E = []
    A = [s["start"] - .2 for s in S]
    for i in range(1, len(A)): E.append((A[i] - .05, "whoosh", .5))
    a = A[0]; E += [(a + .15, "pop", .6), (a + 1.4, "ding", .5)] + [(a + 1.6 + j * (1.2 / 9), "tick", .35, (1200 + 120 * j,)) for j in range(9)]
    a = A[1]; E += [(a + .1, "pop", .5), (a + .45, "pop", .45, (700, 1100)), (a + 1.5, "chime", .4, (660,))]
    a = A[2]; d = (A[3] - A[2])
    E += [(a + .25 + j * (d - 1.0) / 30 + .12, "tick", .3, (1500 + 40 * j,)) for j in range(30)]
    a = A[3]; E += [(a + .3, "pop", .5)] + [(a + .4 + j * .12, "tick", .22, (1400 + 50 * j,)) for j in range(0, 14)]
    a = A[4]; E += [(a + .9 + j * .55, "tick", .22, (1100 + 70 * j,)) for j in range(0, 14)]
    try:
        import render2 as R
        wend = [w for w in S[4]["words"] if w[2].startswith("year")][0][1] - A[4]
        E.append((A[4] + .5, "ding", .35, (1100,)))
        for j, md in enumerate(R.MDAY):
            lo, hi = .5, wend
            for _ in range(40):
                mid = (lo + hi) / 2
                if 365 * R.ease(R.clamp((mid - .5) / (wend - .5))) < md: lo = mid
                else: hi = mid
            E.append((A[4] + hi, "ding", .45, (1000 + 180 * j,)))
    except Exception as e: print("milestone sfx skipped", e)
    a = A[5]; E += [(a + .1 + j * .125, "tick", .3, (2300,)) for j in range(0, int((A[6] - A[5]) / .125) - 1)]
    a = A[6]; E += [(a + 1.2, "chime", .35, (784,)), (a + 2.0, "chime", .35, (988,))]
    a = A[7]; E += [(a + .6, "chime", .5, (523,)), (a + .6, "chime", .4, (784,))]
    return E
if __name__ == "__main__":
    T = json.load(open(sys.argv[1])); data = synth(events(T), T["duration"])
    with wave.open("sfx.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32000)) for v in data))
    print("sfx.wav", len(data) / SR, "s,", len(events(T)), "events")
