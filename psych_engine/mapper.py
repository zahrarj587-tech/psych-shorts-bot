"""Script -> plan.json. Keyword/theme scoring over each sentence plus the idea's title/topic, no consecutive repeat unless
it is a deliberate carry-through, and a safe fallback. Layout names come from engine4.LAY."""
import json, re, sys
STOP = set("a an the and or but if so to of in on at for with you your we our is are was be it its this that these those do does not dont don't can will just than then they them he she his her as by from into out up more most very really even also have has had how what why when who which there their about over".split())
KW = {  # layout: words (exact, or 5-letter prefix for words longer than 4). Ambiguous everyday words are deliberately left out.
 "card": "calendar tomorrow today deadline schedule weekly monthly date",
 "grid": "habit habits routine checklist tasks practice repetition repeat repeated",
 "curve": "compound exponential growth grow grows invest investing interest multiply percent skill skills improve improving",
 "dial": "instantly instant clock minutes seconds late hurry rush quickly",
 "stopwatch": "stopwatch timer sprint race",
 "sprout": "patient patience seed plant planted slowly nurture roots harvest bloom grow growing",
 "bars": "stronger higher level levels rank score increase gain improvement",
 "bars_down": "lose lost fail failure decline worse weaker decrease decreases drop falling",
 "stack": "money rich wealth savings income coins cash dollar dollars invest price wealthy",
 "paths": "choice choose decide decision path road crossroad either options",
 "versus": "versus compare comparison difference between myth",
 "wall": "barrier wall obstacle resistance stuck blocked block",
 "funnel": "filter narrow distraction distractions priorities noise eliminate declutter simplify",
 "loop": "loop loops cycle cycles pattern patterns trigger triggers cue reward rewards addiction spiral",
 "network": "network networking connection connections relationship relationships friends social community belonging",
 "door": "opportunity opportunities doorway enter entrance exit threshold",
 "lock": "lock locked trapped prison secure",
 "key": "key solution unlock hack formula",
 "battery": "energy tired exhausted exhaust drain draining drained fatigue burnout battery recharge sleep",
 "target": "goal goals aim target purpose achieve mission objective",
 "phone": "phone phones scroll scrolling notification notifications instagram tiktok smartphone screen feed",
 "speech": "say said talk talking speak speaking conversation listen words tell argue",
 "hourglass": "lifetime deadline running remaining urgency years aging",
 "crowd": "crowd society everyone opinion opinions judged alone lonely unique",
 "ripple": "ripple ripples wave waves spread influence impact echo radiate contagious mirroring",
 "steps": "step steps gradually incremental journey climb progress baby consistent consistently",
 "couple": "love loved loving relationship relationships partner partners dating couple marriage lover attachment intimacy boyfriend girlfriend husband wife romantic crush",
 "shield": "fear fears afraid scared danger threat protection defend safe safety power control weapon attack toxic manipulation manipulate abuse narcissist narcissists boundaries",
 "brain": "brain brains mind mental psychology think thinking thought thoughts memory memories subconscious cognitive critically bias",
 "price": "cost costs price prices pay paid spend spent buy bought expensive cheap afford debt worth value salary",
 "timepass": "time years year decades days weeks months moments fleeting passing past later eventually forever wait waiting older",
 "mask": "truth fake mask masks lie lies lying pretend pretending authentic persona honest honesty hide hiding secret false illusion",
 "pulse": "feel feelings emotion emotions anxiety anxious attention",
}
KW = {k: v.split() for k, v in KW.items()}
KICK_RULES = [(r"\b(myth|actually|wrong|mistake|lie)\b", "THE MYTH"), (r"\b(problem|struggle|hard|fail|stuck|trap)\b", "THE PROBLEM"),
 (r"\b(because|reason|why|cause)\b", "THE REASON"), (r"\b(try|start|instead|should|need to|replace|change|do this|find|go for)\b", "THE FIX"),
 (r"\b(goal|rule|remember|always|never)\b", "THE RULE")]
def toks(s): return [w for w in re.findall(r"[a-z0-9%']+", s.lower())]
POOL = {
 "card": ["DAY ONE", "START TODAY", "ONE DAY AT A TIME"], "grid": ["SMALL STEPS", "ONE BY ONE", "DAILY ACTIONS"],
 "curve": ["IT ADDS UP", "GROWTH OVER TIME", "THE LONG GAME"], "dial": ["TIME MATTERS", "TICK TOCK", "WATCH THE CLOCK"],
 "stopwatch": ["NO SHORTCUTS", "RACING THE CLOCK", "TOO FAST"], "sprout": ["LET IT GROW", "GROWTH TAKES TIME", "SLOW AND STEADY"],
 "bars": ["STEP BY STEP", "LEVEL UP", "BUILD IT UP"], "bars_down": ["LOSING GROUND", "THE DROP", "WHAT IT COSTS"],
 "stack": ["BUILD IT UP", "LAYER BY LAYER", "STACK IT UP"], "paths": ["TWO PATHS", "CHOOSE YOUR PATH", "THE CHOICE"],
 "versus": ["TWO SIDES", "THIS VS THAT", "THE DIFFERENCE"], "wall": ["THE BARRIER", "WHAT BLOCKS YOU", "HITTING A WALL"],
 "funnel": ["FILTER THE NOISE", "NARROW YOUR FOCUS", "CUT THE EXTRAS"], "loop": ["THE LOOP", "ROUND AND ROUND", "BREAK THE CYCLE"],
 "network": ["CONNECTED", "YOU ARE NOT ALONE", "THE WEB OF PEOPLE"], "door": ["A NEW START", "OPEN THE DOOR", "THE NEXT STEP"],
 "lock": ["LOCKED IN", "WHAT HOLDS YOU", "UNDER LOCK"], "key": ["THE KEY", "THE SIMPLE FIX", "UNLOCK IT"],
 "battery": ["RUNNING LOW", "YOUR ENERGY", "DRAINED"], "target": ["STAY ON TARGET", "THE GOAL", "AIM TRUE"],
 "phone": ["THE PHONE TRAP", "PUT IT DOWN", "SCREEN TIME"], "speech": ["WORDS MATTER", "WHAT YOU SAY", "THE CONVERSATION"],
 "hourglass": ["TIME IS LIMITED", "SAND RUNNING OUT", "WHILE YOU CAN"], "crowd": ["YOU VS THE CROWD", "STAND OUT", "EVERYONE ELSE"],
 "ripple": ["THE RIPPLE EFFECT", "IT SPREADS", "WIDER AND WIDER"], "steps": ["SMALL STEPS", "STEP BY STEP", "KEEP CLIMBING"],
 "couple": ['LOVE AND TRUST', 'TWO PEOPLE', 'IN A RELATIONSHIP'],
 "shield": ['PROTECT YOURSELF', 'STAND YOUR GROUND', 'GUARD UP'],
 "brain": ['YOUR BRAIN', 'THE MIND AT WORK', 'HOW YOU THINK'],
 "price": ['THE PRICE', 'WHAT IT COSTS', 'WORTH IT?'],
 "timepass": ['TIME PASSES', 'DAY BY DAY', 'GIVE IT TIME'],
 "mask": ['THE MASK', 'WHO YOU REALLY ARE', 'BEHIND THE FACE'],
 "neutral": ["THINK ABOUT IT", "THE IDEA", "KEEP THIS IN MIND", "WORTH KNOWING", "HERE IS THE THING", "REMEMBER THIS"],
 "pulse": ["THINK ABOUT IT", "THE IDEA", "KEEP THIS IN MIND", "WORTH KNOWING"], "generic": ["THE IDEA"]}
def concept(s):
    m = re.match(r"^(?:this|that) is (?:the |called )?([A-Z][\w'-]+(?: [A-Za-z][\w'-]+){0,3})[.!]?$", s.strip())
    return m.group(1).upper() if m else None
def label_for(s, layout="pulse", i=0, title="", used=None):
    used = used if used is not None else set()
    words = re.findall(r"[A-Za-z0-9%']+", s); txt = " ".join(words)
    c = concept(s)
    if c and len(c) <= 24: return c if len(c.split()) > 1 else "THE " + c
    if i == 0 and title and len(title) <= 24 and len(title.split()) <= 4:
        t = re.sub(r"^(The|A|An) ", "", title).upper() if len(title) > 24 else title.upper()
        used.add(t); return t
    if len(words) <= 5 and len(txt) <= 22 and 1 <= len(words) and words[0].lower() not in ('and', 'but', 'or', 'they', 'it', 'its', 'he', 'she', 'then', 'this', 'that', 'these', 'those', 'there', 'you', 'your', 'we', 'i', 'their', 'his', 'her', 'not', 'if', 'so', 'when'): return txt.upper().replace("'", "'")
    for p in POOL.get(layout, POOL["pulse"]):
        if p not in used: used.add(p); return p
    return POOL.get(layout, POOL["pulse"])[0]
def score(sent, topic_words):
    t = toks(sent); sc = {}
    for lay, stems in KW.items():
        n = sum(1 for w in t if any(w == s or (len(s) > 3 and w.startswith(s) and len(w) - len(s) <= 3) for s in stems))
        if n: sc[lay] = n + .2 * sum(1 for w in topic_words if any(w == s for s in stems))
    return sc
def plan(sentences, title="", query="", bank=None):
    topic = [w for w in toks(title + " " + query) if w not in STOP]
    out = []; prev = None; used = {}; used_labels = set()
    for i, s in enumerate(sentences):
        sc = score(s, topic)
        for l in list(sc): sc[l] -= .6 * used.get(l, 0)          # variety across the whole video
        if prev in sc: sc[prev] -= 1.2                             # avoid back-to-back repeat
        best = max(sc, key=sc.get) if sc and max(sc.values()) > .3 else None
        reason = "keyword" if best else "fallback"
        if best is None:
            best = "pulse" if prev != "pulse" else "ripple"
        P = {}
        if best == "stack" and re.search(r"money|rich|wealth|cash|coin|pay|income", s.lower()): P["coins"] = True; best = "coins" if False else best
        if best == "stopwatch": P["shake"] = True
        if best == "bars_down": P["down"] = True
        if best == "curve": P["pa"] = 0; P["pb"] = 1
        kick = "THE HOOK" if i == 0 else ("THE TAKEAWAY" if i == len(sentences) - 1 else next((k for r, k in KICK_RULES if re.search(r, s.lower())), "THE IDEA"))
        out.append(dict(layout=best, kicker=kick, label=label_for(s, best if reason == "keyword" else "neutral", i, title, used_labels), P=P, why=reason, sent=s)); used[best] = used.get(best, 0) + 1; prev = best
    return out
if __name__ == "__main__":
    T = json.load(open("timing.json")); idea = json.load(open("idea.json"))
    import os
    bk = os.path.join(os.path.dirname(os.path.realpath(__file__)), "baked", f"{idea.get('id')}.json")
    if os.path.exists(bk):
        pl = json.load(open(bk))
        if len(pl) == len(T["sentences"]):
            json.dump(pl, open("plan.json", "w"), indent=1); [print(p["layout"], "|", p["kicker"], "|", p["label"], "| baked") for p in pl]; raise SystemExit
        print("baked plan length mismatch, using keyword mapper")
    pl = plan([s["text"] for s in T["sentences"]], idea.get("title", ""), idea.get("visual_query", ""))
    json.dump(pl, open("plan.json", "w"), indent=1); [print(p["layout"], "|", p["kicker"], "|", p["label"], "|", p["why"], "|", p["sent"][:60]) for p in pl]
