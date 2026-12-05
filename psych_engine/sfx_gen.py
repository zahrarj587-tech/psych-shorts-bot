"""Generic SFX for any timing.json: whoosh at each line change, pop on entry, soft tick per word, chime at the end."""
import json, sys, wave, struct
import sfx
T = json.load(open("timing.json")); S = T["sentences"]; E = []
for i, s in enumerate(S):
    a = s["start"] - .2
    if i: E.append((a - .05, "whoosh", .45))
    E.append((a + .15, "pop", .5))
    for j, w in enumerate(s["words"][::2]): E.append((w[0], "tick", .12, (1500 + 60 * (j % 6),)))
E.append((S[-1]["start"] + .6, "chime", .45, (523,))); E.append((S[-1]["start"] + .6, "chime", .35, (784,)))
data = sfx.synth(E, T["duration"])
with wave.open("sfx.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sfx.SR); w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32000)) for v in data))
print("sfx", len(E))
