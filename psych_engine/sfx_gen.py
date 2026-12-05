"""Sound design for any timing.json: the accents sit on the motion, not on a fixed grid.
   handover: a soft whoosh whose body crosses the cut, plus a quiet click exactly on it
   morph: a low airy swell while the centre shape glides to its new place
   settle: a warm, quiet ding when the shape arrives
   captions: a light tick every third word, quiet enough to sit under the voice
   final: the closing chime
"""
import json, sys, wave, struct
import sfx
T = json.load(open("timing.json")); S = T["sentences"]; E = []
for i, s in enumerate(S):
    a = s["start"]
    if i:
        E.append((a - .18, "whoosh", .55))
        E.append((a, "tick", .10, (2600,)))
        E.append((a + .05, "whoosh", .20))
        E.append((a + .62, "ding", .15, (990,)))
    else:
        E.append((a + .10, "whoosh", .26))
        E.append((a + .55, "ding", .14, (990,)))
    for j, w in enumerate(s["words"][::3]): E.append((w[0], "tick", .07, (1500 + 60 * (j % 6),)))
E.append((S[-1]["start"] + .6, "chime", .45, (523,))); E.append((S[-1]["start"] + .6, "chime", .35, (784,)))
data = sfx.synth(E, T["duration"])
with wave.open("sfx.wav", "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(sfx.SR); w.writeframes(b"".join(struct.pack("<h", int(max(-1, min(1, v)) * 32000)) for v in data))
print("sfx", len(E))
