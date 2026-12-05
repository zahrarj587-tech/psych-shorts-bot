"""Pick the idea for this run.

Order of preference:
  1. Ask a free model for a brand new story idea (Pollinations, free, no key, rate limited per IP).
  2. Validate it hard: length, sentence shape, characters, no repeats, and a lesson at the end.
  3. If the model fails, rate limits, or writes something invalid three times, fall back to the
     first idea in data/ideas_pool.json that has not been published yet, so a run never dies.

The idea is written to data/ideas.json with a scene plan (layout, kicker and headline per sentence),
so the pictures act out the story instead of falling back to the keyword mapper.

Nothing else is written. data/ideas_pool.json is tracked, and the workflow ends with a
`git pull --rebase`, so a modified pool would break that step. Repeat protection therefore comes
from data/published_ids.json (every title already published) plus the pool titles.
"""
import json
import re
import secrets
import time
import urllib.error
import urllib.request
from pathlib import Path

POOL_FILE = Path("data/ideas_pool.json")
PUBLISHED_FILE = Path("data/published_ids.json")
IDEAS_FILE = Path("data/ideas.json")

# the layouts the render engine can draw, with what each one looks like on screen
LAYOUTS = {
    "phone": "a phone screen, notifications, scrolling",
    "speech": "a speech bubble, a conversation",
    "crowd": "many identical dots, being one of many, alone in a crowd",
    "network": "connected dots, a circle of people, a social web",
    "couple": "two figures and a heart, love, a partner",
    "door": "an open door, an arrival, a threshold",
    "mask": "a mask, hiding a feeling, pretending",
    "pulse": "a single pulsing dot, a feeling, a heartbeat, attention",
    "ripple": "rings spreading outward, an effect that spreads",
    "sprout": "a small plant growing, patience, slow growth",
    "curve": "a rising curve, growth over time",
    "bars": "bars rising, progress, levels going up",
    "bars_down": "bars falling, decline, something getting worse",
    "wall": "a brick wall, a barrier, something that does not move",
    "lock": "a padlock, being trapped, being stuck in place",
    "key": "a key, the solution, the way out",
    "funnel": "lines narrowing, focus, a room closing in, filtering",
    "loop": "a loop, a repeating cycle, a habit",
    "target": "a target, a goal, aiming",
    "battery": "a battery draining, energy, exhaustion",
    "hourglass": "an hourglass, limited time",
    "brain": "a brain, the mind at work, thinking",
    "price": "a price tag, money, cost",
    "steps": "steps, small progress, one step at a time",
    "shield": "a shield, protection, safety, standing your ground",
    "paths": "two paths, a choice",
    "versus": "two sides, a comparison",
    "stack": "stacked layers or coins, building something up",
    "grid": "a grid of checkboxes, routine, daily actions",
    "dial": "a clock face, time, hurry",
    "timepass": "time passing, years going by",
}
KICKERS = ["THE STORY", "THE TURN", "THE LESSON", "THE TAKEAWAY"]

# if the model writes a headline that is too long or not a clean phrase, use a plain one that fits
SAFE_LABELS = {
    "phone": ("THE MESSAGE", "ON THE SCREEN"),
    "speech": ("WHAT SHE SAID", "THE CONVERSATION"),
    "crowd": ("ONE OF MANY", "EVERYONE ELSE"),
    "network": ("THE CIRCLE", "WHO YOU KNOW"),
    "couple": ("THE TWO OF THEM", "CLOSE TO SOMEONE"),
    "door": ("THE DOOR", "LEAVING IT BEHIND"),
    "mask": ("THE MASK", "WHAT SHE SHOWED"),
    "pulse": ("THE FEELING", "IT STAYS WITH YOU"),
    "ripple": ("IT SPREADS", "THE AFTERMATH"),
    "sprout": ("SLOW GROWTH", "IT TAKES TIME"),
    "curve": ("THE CURVE", "OVER TIME"),
    "bars": ("THE PROGRESS", "IT ADDS UP"),
    "bars_down": ("SLIPPING DOWN", "THE DECLINE"),
    "wall": ("THE WALL", "SOMETHING IN THE WAY"),
    "lock": ("LOCKED IN", "THE TRAP"),
    "key": ("THE WAY OUT", "THE KEY"),
    "funnel": ("IT NARROWS", "LESS AND LESS"),
    "loop": ("THE SAME LOOP", "OVER AND OVER"),
    "target": ("THE GOAL", "AIMING AT IT"),
    "battery": ("RUNNING LOW", "THE ENERGY"),
    "hourglass": ("NOT MUCH TIME", "THE CLOCK"),
    "brain": ("THE MIND", "THINKING IT THROUGH"),
    "price": ("THE COST", "WHAT IT COSTS"),
    "steps": ("STEP BY STEP", "ONE STEP AT A TIME"),
    "shield": ("THE SHIELD", "PROTECTING HERSELF"),
    "paths": ("THE CHOICE", "TWO WAYS"),
    "versus": ("SIDE BY SIDE", "THE DIFFERENCE"),
    "stack": ("BUILDING IT UP", "LAYER BY LAYER"),
    "grid": ("THE ROUTINE", "DAY AFTER DAY"),
    "dial": ("THE CLOCK", "NO TIME LEFT"),
    "timepass": ("TIME PASSES", "YEARS LATER"),
}

ENDPOINT = "https://text.pollinations.ai/openai"
MODEL = "openai"
ATTEMPTS = 3
MIN_GAP = 50          # the free tier allows one text request at a time, 45 seconds apart
MAX_WAIT = 90         # never sit waiting longer than this; the pool fallback is cheaper

# a headline is drawn at 66px on a 1080 wide frame; past this width it runs off the edge
LABEL_MAX_CHARS, LABEL_MAX_PX = 26, 950
try:
    from PIL import ImageFont
    _LABEL_FONT = ImageFont.truetype(str(Path(__file__).resolve().parent.parent / "psych_engine" / "assets" / "fonts" / "Poppins-Bold.ttf"), 66)
except Exception:
    _LABEL_FONT = None


def label_fits(label):
    if _LABEL_FONT is None:
        return len(label) <= 24
    return _LABEL_FONT.getlength(label) - 1.5 * (len(label) - 1) <= LABEL_MAX_PX


MIN_WORDS, MAX_WORDS = 72, 110
MIN_SENT, MAX_SENT = 7, 10
MAX_WORD_LEN = 18

BANNED = re.compile(r"[0-9\-–—−_/\\()\[\]{}:;\"“”«»&%$#@*+=<>|~^]")
ALLOWED = re.compile(r"^[A-Za-z ,.'!?]+$")


def load_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def used_lines(pool, published):
    """Titles and themes already used, newest first, for the prompt and for the repeat check."""
    pub_ids = {p.get("id") for p in published if isinstance(p, dict)}
    titles = [p.get("title", "") for p in published if isinstance(p, dict)]
    for item in pool:
        if item.get("id") in pub_ids:
            continue
        titles.append(item.get("title", ""))
    return [t for t in titles if t]


def prompt_for(titles, seed):
    recent = "\n".join(f"- {t}" for t in titles[:80])
    layout_list = "\n".join(f"  {k}: {v}" for k, v in LAYOUTS.items())
    return f"""You write scripts for a YouTube Shorts channel about psychology and human behavior, in English.

Write ONE new video idea. Rules, all mandatory:
- It is a STORY, not a list of advice. Set up a concrete situation with one named character (a first name), let something happen, and let a turn or realisation land.
- Inside the story there is one genuinely useful piece of information about how the mind or behavior works, shown through what happens, not lectured.
- It ends on ONE clear lesson, spoken straight to the viewer in the last sentence, and that sentence must contain the word you or your. Example shape: "Next time you feel unsure, watch how you stand."
- 8 sentences exactly. Between 72 and 110 words in total. Each sentence between 6 and 18 words.
- Plain English only. No digits, no dashes, no hyphens, no quotes, no brackets, no colons, no semicolons, no emoji, no abbreviations with dots. Only letters, commas, apostrophes, full stops, question marks and exclamation marks.
- Every sentence must be a complete sentence a person could say out loud.
- Do not use any of the titles or subjects below, and do not write another video about the same theme.

Variation seed for this run: {seed}. Use it to push yourself away from the first subject you think of, and pick a specific, less obvious corner of psychology.

Already used, do not repeat or paraphrase any of these:
{recent}

Layouts you may use:
{layout_list}

- Then plan the pictures, one scene per sentence, in the same order, so the visuals act out the story.
  Each scene picks ONE layout from that list and gives it a short headline.
  The headline is written on screen above the scene: uppercase, at most 24 characters (shorter is better), a complete natural phrase in plain English, for example "THE VOICEMAIL" or "SHE SAID SHE WAS FINE". Never a fragment, never a single word, never cut short.
  The kicker says which beat of the story the scene is: exactly one of THE STORY, THE TURN, THE LESSON, THE TAKEAWAY. Start with THE STORY, move to THE TURN, and make the last scene THE TAKEAWAY. At most two scenes are THE LESSON.
  Do not use the same layout twice in a row.

Reply with ONE JSON object and nothing else, no markdown, no explanation:
{{"title": "under 60 characters, no hashtags", "theme": "two or three words naming the subject", "hook": "one sentence that makes someone stop scrolling", "visual_query": "three or four words describing the imagery", "script": "the eight sentences", "scenes": [{{"layout": "one name from the list", "kicker": "THE STORY", "label": "SHORT HEADLINE"}}]}}
The scenes array has exactly as many entries as the script has sentences, in the same order."""


def ask(titles, seed):
    body = json.dumps({
        "model": MODEL,
        "messages": [
            {"role": "system", "content": "You reply with one JSON object and nothing else."},
            {"role": "user", "content": prompt_for(titles, seed)},
        ],
        "temperature": 0.9,
    }).encode()
    req = urllib.request.Request(ENDPOINT, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=90) as r:
        data = json.loads(r.read().decode("utf-8", "replace"))
    text = data["choices"][0]["message"]["content"].strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    return json.loads(text[start:end + 1])


def sentences(script):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", script.strip()) if s.strip()]


def check(idea, titles):
    """Return None when the idea is usable, otherwise the reason it is not."""
    if not isinstance(idea, dict):
        return "not a JSON object"
    for key in ("title", "theme", "hook", "script"):
        if not isinstance(idea.get(key), str) or not idea[key].strip():
            return f"missing {key}"
    script = " ".join(idea["script"].split())
    if BANNED.search(script):
        return "banned character (digit, dash, quote, bracket or symbol) in the script"
    if not ALLOWED.match(script):
        return "characters outside letters, commas, apostrophes and sentence marks"
    sents = sentences(script)
    if not MIN_SENT <= len(sents) <= MAX_SENT:
        return f"{len(sents)} sentences, need {MIN_SENT} to {MAX_SENT}"
    for s in sents:
        n = len(s.split())
        if n < 4 or n > MAX_WORD_LEN:
            return f"a sentence has {n} words: {s[:60]}"
    words = script.split()
    if not MIN_WORDS <= len(words) <= MAX_WORDS:
        return f"{len(words)} words, need {MIN_WORDS} to {MAX_WORDS} (about 30 seconds minimum)"
    last = sents[-1].lower()
    if "you" not in last and not re.match(r"^(remember|notice|name|stop|ask|say|keep|choose|never|always|next time|the lesson|the takeaway|here is)", last):
        return "the last sentence is not a lesson addressed to the viewer"
    if idea["theme"].lower() in {t.lower() for t in titles}:
        return "theme repeats an earlier title"
    def toks(t):
        return {w for w in re.findall(r"[a-z]{4,}", t.lower())}
    new = toks(idea["title"] + " " + idea["script"])
    for t in titles:
        old = toks(t)
        if old and len(new & old) / len(old | new) > 0.5:
            return f"too close to an earlier idea: {t[:50]}"
    return None


def clean_plan(idea, sents):
    """The scene plan the model wrote, repaired where it is only slightly off, or (None, reason)."""
    raw = idea.get("scenes")
    if not isinstance(raw, list):
        return None, "no scenes array"
    if len(raw) != len(sents):
        return None, f"{len(raw)} scenes for {len(sents)} sentences"
    plan, notes = [], []
    for i, sc in enumerate(raw, 1):
        if not isinstance(sc, dict):
            return None, f"scene {i} is not an object"
        layout = str(sc.get("layout", "")).strip().lower()
        kicker = " ".join(str(sc.get("kicker", "")).split()).upper()
        label = " ".join(str(sc.get("label", "")).split()).upper()
        if layout not in LAYOUTS:
            layout = "ripple" if plan and plan[-1]["layout"] == "pulse" else "pulse"
            notes.append(f"scene {i} layout replaced with {layout}")
        if kicker not in KICKERS:
            kicker = "THE TAKEAWAY" if i == len(raw) else ("THE STORY" if i <= len(raw) // 2 else "THE TURN")
            notes.append(f"scene {i} kicker replaced with {kicker}")
        if (not 4 <= len(label) <= LABEL_MAX_CHARS or not label_fits(label)
                or not re.match(r"^[A-Z0-9 ,.'!?]+$", label) or len(label.split()) < 2):
            fixed = "REMEMBER THIS" if i == len(raw) else SAFE_LABELS[layout][(i - 1) % 2]
            notes.append(f"scene {i} headline {label!r} replaced with {fixed!r}")
            label = fixed
        plan.append({"layout": layout, "kicker": kicker, "label": label, "why": "model"})
    for i in range(1, len(plan)):
        if plan[i]["layout"] == plan[i - 1]["layout"]:
            notes.append(f"scenes {i} and {i + 1} share a layout")
    if plan[-1]["kicker"] not in ("THE TAKEAWAY", "THE LESSON"):
        plan[-1]["kicker"] = "THE TAKEAWAY"
    for n in notes:
        print("plan note: " + n)
    return plan, None


def retry_after(e):
    try:
        v = e.headers.get("Retry-After")
        return int(float(v)) if v else MIN_GAP
    except Exception:
        return MIN_GAP


def generate(titles):
    seed = secrets.token_hex(3)
    for attempt in range(1, ATTEMPTS + 1):
        try:
            idea = ask(titles, seed)
            problem = check(idea, titles)
            if problem:
                print(f"attempt {attempt}: rejected, {problem}")
                if attempt < ATTEMPTS:
                    time.sleep(MIN_GAP)
                continue
            plan, why_not = clean_plan(idea, sentences(" ".join(idea["script"].split())))
            if plan is None:
                print(f"attempt {attempt}: script is good, plan dropped ({why_not}), mapper will plan it")
            idea["plan"] = plan
            return idea
        except urllib.error.HTTPError as e:
            if e.code == 402:
                wait = retry_after(e)
                print(f"attempt {attempt}: free tier busy, next slot in {wait}s")
                if wait > MAX_WAIT or attempt == ATTEMPTS:
                    return None
                time.sleep(wait + 3)
            else:
                print(f"attempt {attempt}: model call failed, HTTP {e.code}")
                if attempt == ATTEMPTS:
                    return None
                time.sleep(5 * attempt)
        except Exception as e:
            print(f"attempt {attempt}: model call failed, {e}")
            if attempt == ATTEMPTS:
                return None
            time.sleep(5 * attempt)
    return None


def fallback(pool, published):
    pub = {p.get("id") for p in published if isinstance(p, dict)}
    left = [i for i in pool if i.get("id") not in pub]
    # prefer a pool idea long enough for a thirty second video, the pool is old and most of it is short
    for item in left:
        if len(str(item.get("script", "")).split()) >= 70:
            print(f"falling back to pool idea {item['id']}: {item.get('title', '')}")
            return item
    for item in left:
        print(f"falling back to pool idea {item['id']}: {item.get('title', '')} (short, under thirty seconds)")
        return item
    print("every pool idea is published, reusing the oldest one")
    return pool[0]


def main():
    pool = load_json(POOL_FILE, [])
    published = load_json(PUBLISHED_FILE, [])
    titles = used_lines(pool, published)

    idea = generate(titles)
    if idea:
        new_id = max([i.get("id", 0) for i in pool] + [p.get("id", 0) for p in published if isinstance(p, dict)] + [0]) + 1
        idea = {
            "id": new_id,
            "title": " ".join(idea["title"].split()),
            "theme": " ".join(idea["theme"].split()),
            "hook": " ".join(idea["hook"].split()),
            "visual_query": " ".join(str(idea.get("visual_query", idea["theme"])).split()),
            "script": " ".join(idea["script"].split()),
            "plan": idea.get("plan"),
            "source": "model",
        }
        print(f"generated idea {new_id}: {idea['title']} (theme: {idea['theme']}, "
              f"{len(idea['script'].split())} words, plan: {'yes' if idea.get('plan') else 'no'})")
    else:
        idea = fallback(pool, published)

    IDEAS_FILE.write_text(json.dumps([idea], indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"selected idea {idea['id']}: {idea.get('title', '')}")


if __name__ == "__main__":
    main()
