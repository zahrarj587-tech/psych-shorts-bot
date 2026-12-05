"""v4 continuous-scene engine. One pool of tokens persists for the whole video; every scene is a *layout* that assigns
targets to those tokens, and between scenes each token glides (spring) from its old place to its new one. Unused tokens
become drifting dust. Strokes (lines, labels) are overlays that fade after the tokens arrive.
Usage (cwd has timing.json + plan.json + voice.mp3 + sfx.wav + bed.wav):  python engine4.py out.mp4 [a b]"""
import json, math, os, sys, random, subprocess
from PIL import Image, ImageChops
import render2 as R
from render2 import St, AMB, LT, DIM, GH, TILE, GRN, BROWN, clamp, ease, eo, back, lerp, finish, font, S, W, H, FPS, SEN, DUR, A, spaced
CORAL = (232, 100, 96); GOLD = (255, 214, 140); NAVY = (16, 32, 56); N = 40
PLAN = json.load(open("plan.json"))
def mixc(a, b, k): return tuple(int(lerp(a[i], b[i], k)) for i in range(3))
def T(x, y, w, h=None, rad=1, fill=AMB, out=None, ow=0, a=1): return (x, y, w, h or w, rad, fill, out, ow, a)
def dust(i, u):
    return (120 + (i * 173) % 760 + 14 * math.sin(u * .5 + i), 150 + ((i * 97) % 700 - u * 14) % 720, 9 + (i % 3) * 3, 9 + (i % 3) * 3, 1, GH, None, 0, .7)
# ---------------- layouts: fn(u,d,P) -> {token_index: T(...)} ----------------
LAY = {}; OV = {}
def layout(*names):
    def deco(f):
        for n in names: LAY[n] = f
        return f
    return deco
def overlay(*names):
    def deco(f):
        for n in names: OV[n] = f
        return f
    return deco
def curve_xy(s): return (110 + 790 * s, 860 - 700 * (1.01 ** (365 * s) - 1) / (1.01 ** 365 - 1))
@layout("card", "card_coin", "card_dumbbell")
def l_card(u, d, P):
    k = back(u / .6); o = {0: T(500, 520, 260, 330, .12, TILE, AMB, 4), 1: T(500, 395, 260, 80, .3, AMB)}
    ic = P.get("icon", "coin")
    if ic == "coin":
        y = lerp(240, 770, ease((u - .9) / .5)) - (abs(math.sin((u - 1.4) * 7)) * 40 * math.exp(-(u - 1.4) * 3.5) if u > 1.4 else 0)
        o[2] = T(760, y, 80, 66, 1, AMB, GOLD, 3)
    else:
        bob = abs(math.sin(u * 2.2)) * 14; y = 700 - bob
        o[2] = T(700, y, 46, 130, .3, LT); o[3] = T(780, y, 46, 130, .3, LT); o[4] = T(740, y, 80, 14, .5, LT)
        o[5] = T(660, y, 26, 90, .3, LT); o[6] = T(820, y, 26, 90, .3, LT)
    return o
@overlay("card", "card_coin", "card_dumbbell")
def o_card(st, S_, u, d, P):
    st.Tx(500, 405, "DAY", 38, (52, 34, 10), "sb"); st.Tx(500, 560, "1", 190, LT, "xb")
    if P.get("icon", "coin") == "coin": st.Tx(S_[2][0], S_[2][1] - 2, "$", 56, (120, 66, 10), "xb")
@layout("grid", "checklist")
def l_grid(u, d, P):
    o = {}
    for i in range(25):
        r, c = divmod(i, 5); t0 = .5 + i * max(.1, (d - 1.6) / 25); on = clamp((u - t0) / .3)
        o[i] = T(500 + (c - 2) * 130, 330 + r * 118, lerp(100, 104, on), lerp(100, 104, on), .22, mixc(TILE, (40, 64, 100), on), mixc(GH, AMB, on), 4)
    return o
@overlay("grid", "checklist")
def o_grid(st, S_, u, d, P):
    for i in range(25):
        r, c = divmod(i, 5); t0 = .5 + i * max(.1, (d - 1.6) / 25); k = back((u - t0) / .3)
        if k > 0: x, y = 500 + (c - 2) * 130, 330 + r * 118; st.L([(x - 21 * k, y + 2), (x - 6 * k, y + 18 * k), (x + 24 * k, y - 18 * k)], 9, AMB)
@layout("curve", "curve_counter")
def l_curve(u, d, P):
    pa, pb = P.get("pa", 0), P.get("pb", 1); wend = P.get("wend", d - .6)
    p = lerp(pa, pb, ease((u - .3) / max(.5, wend - .3))); o = {}
    for i in range(24):
        s = i / 23; x, y = curve_xy(s); on = s <= p + 1e-6
        o[i] = T(x, y, 20 if on else 8, 20 if on else 8, 1, LT if on else GH)
    return o
@overlay("curve", "curve_counter")
def o_curve(st, S_, u, d, P):
    pa, pb = P.get("pa", 0), P.get("pb", 1); wend = P.get("wend", d - .6)
    p = lerp(pa, pb, ease((u - .3) / max(.5, wend - .3)))
    st.L([(110, 860), (110, 140)], 4, DIM); st.L([(110, 860), (900, 860)], 4, DIM); st.Tx(175, 152, "RESULT", 28, DIM, "md"); st.Tx(505, 930, "TIME", 30, DIM, "md")
    pts = [curve_xy(i / 120 * p) for i in range(121)]
    if p > .004: st.L(pts, 10, AMB, glow=True)
    if P.get("counter") or True:
        dd = 365 * p
        if P.get("counter"):
            bump = 0.0
            for (m, lab), md in zip(R.MS, R.MDAY):
                if dd >= md:
                    mx, my = 110 + 790 * md / 365, R.ymap(m); k = back((dd - md) / 18.0)
                    st.E(mx, my, 12 * k + 8, 12 * k + 8, out=LT, w=2); st.R(mx - 52 * k, my - 80 * k, mx + 52 * k, my - 40 * k, 14 * k, fill=TILE, out=AMB, w=3); st.Tx(mx, my - 60 * k, lab, 30 * k, LT, "bd")
                    bump = max(bump, max(0, 1 - (dd - md) / 10.0))
            cs = 1 + .12 * bump * math.sin(min(1, bump) * math.pi * .9)
            st.Tx(505, 150, f"{R.val(dd):.1f}x", int(190 * cs), LT, "xb"); st.Tx(505, 262, f"DAY {int(dd)}" if p < .995 else "IN ONE YEAR", 34, DIM, "md")
@layout("dial", "stopwatch", "clock")
def l_dial(u, d, P):
    jx = math.sin(u * 40) * 3 if P.get("shake") else 0; cx, cy = 500 + jx, 540
    o = {0: T(cx, cy, 470, 470, 1, TILE, LT, 12), 13: T(cx, cy, 30, 30, 1, LT), 14: T(cx, 265, 70, 48, .3, AMB)}
    for i in range(12):
        a = i * math.pi / 6; o[1 + i] = T(cx + math.sin(a) * 200, cy - math.cos(a) * 200, 14, 14, 1, DIM)
    return o
@overlay("dial", "stopwatch", "clock")
def o_dial(st, S_, u, d, P):
    cx, cy = 500, 540; a = u * 9.5 if P.get("fast", True) else u * 2.4
    st.L([(cx, cy), (cx + math.sin(a) * 170, cy - math.cos(a) * 170)], 10, AMB, glow=True); st.E(cx, cy, 16, 16, fill=LT)
    if P.get("text"): z = 1 + .08 * abs(math.sin(u * 6)); st.Tx(500, 890, P["text"], int(130 * z), AMB, "xb")
@layout("sprout")
def l_sprout(u, d, P):
    h = ease(u / max(1, d - .4)); sway = math.sin(u * 1.2) * 10
    o = {0: T(500, 570, 640, 640, 1, NAVY, (54, 72, 106), 4), 1: T(500, 800, 540, 110, 1, BROWN), 12: T(500, 790, 30, 22, 1, (140, 92, 56))}
    for j in range(8):
        on = clamp(h * 8 - j); sw = sway * ((j + 1) / 8) ** 2
        o[2 + j] = T(500 + sw, 790 - j * 52 - 26 * on, 14, 4 + 62 * on, .5, GRN) if on > 0 else T(500, 790, 4, 4, 1, GRN)
    for sgn, j, idx in ((-1, 3, 10), (1, 5, 11)):
        k = clamp(h * 8 - j - .5); sw = sway * ((j + 1) / 8) ** 2
        o[idx] = T(500 + sw, 790 - j * 52 - 20, 3, 3, 1, GRN)
    return o
@overlay("sprout")
def o_sprout(st, S_, u, d, P):
    h = ease(u / max(1, d - .4)); sway = math.sin(u * 1.2) * 10
    for sgn, j in ((-1, 2), (1, 4), (-1, 5), (1, 6)):
        k = clamp(h * 8 - j - .3)
        if k <= 0: continue
        sw = sway * ((j + 1) / 8) ** 2; bx, by = 500 + sw, 790 - j * 52 - 10; L = (150 - 12 * j) * k
        mid = [(bx + sgn * L * t, by - L * .55 * t - 55 * k * math.sin(math.pi * t) * (1 - .3 * t)) for t in [i / 12 for i in range(13)]]
        lo = [(bx + sgn * L * t, by - L * .55 * t + 22 * k * math.sin(math.pi * t)) for t in [i / 12 for i in range(12, -1, -1)]]
        st.Poly(mid + lo, GRN); st.L([(bx, by), (bx + sgn * L * .8, by - L * .44)], 3, (40, 150, 110))
@layout("bars", "bars_down")
def l_bars(u, d, P):
    hs = [150, 230, 320, 430, 560]; down = P.get("down"); hs = hs[::-1] if down else hs; o = {}
    for i, h in enumerate(hs):
        k = clamp(back((u - .2 - i * .25) / .6)); hh = max(8, h * k); last = i == 4
        o[i] = T(190 + i * 140 + 50, 820 - hh / 2, 100, hh, .15, (CORAL if down else AMB) if last else TILE, None if last else DIM, 3)
    return o
@overlay("bars", "bars_down")
def o_bars(st, S_, u, d, P): st.L([(130, 825), (870, 825)], 4, GH)
@layout("stack", "coins", "blocks")
def l_stack(u, d, P):
    o = {}
    for i in range(7):
        q = ease((u - .15 - i * .35) / .5); y = 790 - i * 82; w = 300 - i * 18
        o[i] = T(500, lerp(y - 460, y, q), w, 70, .5 if P.get("coins") else .2, AMB if (i == 6 or P.get("coins")) else TILE, GOLD if P.get("coins") else AMB, 4)
    return o
@overlay("stack", "coins", "blocks")
def o_stack(st, S_, u, d, P): pass
@layout("paths")
def l_paths(u, d, P):
    pts = [(500, 850), (500, 780), (500, 710), (500, 640), (500, 600)]
    right = [(500 + 46 * i, 600 - 70 * i + (0)) for i in range(1, 6)]; left = [(500 - 46 * i, 600 - 70 * i) for i in range(1, 6)]
    p = ease((u - .3) / max(1, d - .8)) * 14; o = {}
    allr = pts + right
    for i, (x, y) in enumerate(left): o[i] = T(x, y, 16, 16, 1, GH)
    for i, (x, y) in enumerate(allr): o[5 + i] = T(x, y, 18, 18, 1, AMB if p > i else GH)
    rp = min(p, len(allr) - 1); i0 = int(rp); i1 = min(len(allr) - 1, i0 + 1); f = rp - i0
    o[20] = T(lerp(allr[i0][0], allr[i1][0], f), lerp(allr[i0][1], allr[i1][1], f), 44, 44, 1, LT, AMB, 6)
    return o
@overlay("paths")
def o_paths(st, S_, u, d, P): st.dash([(270, 200), (270, 140)], 6, DIM); st.dash([(730, 200), (730, 140)], 6, AMB)
@layout("versus")
def l_versus(u, d, P):
    h1 = max(8, 250 * clamp(back((u - .2) / .7))); h2 = max(8, 520 * clamp(back((u - .5) / .8)))
    return {0: T(310, 800 - h1 / 2, 180, h1, .12, TILE, DIM, 4), 1: T(690, 800 - h2 / 2, 180, h2, .12, AMB), 2: T(500, 330, 112 * clamp(back(u / .5)), 112 * clamp(back(u / .5)), 1, TILE, LT, 5)}
@overlay("versus")
def o_versus(st, S_, u, d, P):
    k = clamp(back(u / .5)); st.Tx(500, 332, "VS", 44 * k, LT, "xb"); st.L([(130, 825), (870, 825)], 4, GH)
@layout("wall")
def l_wall(u, d, P):
    o = {}
    for r in range(6):
        for c in range(3):
            i = r * 3 + c; k = clamp((u - .15 - i * .1) / .25); o[i] = T(570 + c * 110 + (r % 2) * 55 - 55 + 52, 780 - r * 85, 104 * k + 1, 72 * k + 1, .12, TILE, DIM, 3)
    t = u - 2.0; p = (ease((t + .2) / .8) if t < .6 else 1 - ease((t - .6) / .8)) if t > -.2 else 0
    o[18] = T(lerp(130, 440, clamp(p)), 700, 60, 60, 1, AMB)
    return o
@overlay("wall")
def o_wall(st, S_, u, d, P): st.L([(130, 825), (870, 825)], 4, GH)
@layout("funnel")
def l_funnel(u, d, P):
    rnd = random.Random(9); o = {}
    for i in range(20):
        x0 = 260 + rnd.random() * 480; y0 = 180 + rnd.random() * 200; t0 = rnd.random() * max(.5, d - 2.0) * .8; q = clamp((u - t0) / 1.4)
        e = ease(q); x = lerp(x0, 500, e); y = lerp(y0, 640, e)
        if i == 0: o[i] = T(lerp(x, 500, ease(q)), lerp(y0, 860, q), 40, 40, 1, AMB)
        else: o[i] = T(x, y, 22 * (1 - .8 * ease((q - .7) / .3)) + 2, 22 * (1 - .8 * ease((q - .7) / .3)) + 2, 1, DIM)
    return o
@overlay("funnel")
def o_funnel(st, S_, u, d, P): st.L([(200, 330), (420, 640), (420, 780)], 8, LT); st.L([(800, 330), (580, 640), (580, 780)], 8, LT)
@layout("loop")
def l_loop(u, d, P):
    cx, cy, r = 500, 520, 240; a = u * 1.6; o = {}
    for i in range(3):
        b = i * 2.094 - 1.57; on = ((a - b) % 6.2832) < 2.0 or a > 6.3
        o[i] = T(cx + r * math.cos(b), cy + r * math.sin(b), 88, 88, 1, AMB if on else TILE, AMB, 5)
    o[3] = T(cx + r * math.cos(a), cy + r * math.sin(a), 40, 40, 1, LT)
    return o
@overlay("loop")
def o_loop(st, S_, u, d, P):
    cx, cy, r = 500, 520, 240; a = u * 1.6
    st.L([(cx + r * math.cos(i / 60 * 6.2832), cy + r * math.sin(i / 60 * 6.2832)) for i in range(61)], 6, GH)
    st.L([(cx + r * math.cos(a - 1.6 * i / 20), cy + r * math.sin(a - 1.6 * i / 20)) for i in range(21)], 12, AMB, glow=True)
NODES = [(500, 520), (250, 330), (750, 330), (220, 700), (780, 700), (500, 220), (500, 830)]
EDGES = [(0, 1), (0, 2), (0, 3), (0, 4), (0, 5), (0, 6), (1, 5), (2, 5), (3, 6), (4, 6)]
@layout("network")
def l_net(u, d, P): return {i: T(x, y, 72 if i == 0 else 48, 72 if i == 0 else 48, 1, AMB if i == 0 else LT) for i, (x, y) in enumerate(NODES)}
@overlay("network")
def o_net(st, S_, u, d, P):
    for j, (a, b) in enumerate(EDGES):
        q = clamp((u - .3 - j * .18) / .5)
        if q > 0: pa, pb = S_[a], S_[b]; st.L([(pa[0], pa[1]), (lerp(pa[0], pb[0], q), lerp(pa[1], pb[1], q))], 5, DIM)
@layout("door")
def l_door(u, d, P):
    o_ = ease((u - .5) / 1.2); w = 360 * (1 - .88 * o_)
    return {0: T(500, 520, 400, 650, .05, (24, 40, 68), DIM, 5), 1: T(500, 520, 360, 620, .03, mixc((70, 52, 36), (255, 190, 100), o_)), 2: T(322, 520, 4, 620, .03, TILE, LT, 3), 3: T(500, 520, 2, 2, 1, AMB)}
@overlay("door")
def o_door(st, S_, u, d, P):
    o_ = ease((u - .5) / 1.2); wd = 360 * (1 - .8 * o_); sk = 70 * o_
    if o_ > .02:
        st.Poly([(320, 840), (680, 840), (700 + 160 * o_, 905), (340 + 160 * o_, 905)], (255, 205, 130)) if False else None
        for r in range(6): st.L([(500, 520), (430 + r * 28, 880)], 2, (255, 214, 140)) if False else None
    st.Poly([(320, 210), (320 + wd, 210 + sk), (320 + wd, 830 - sk), (320, 830)], TILE); st.L([(320, 210), (320 + wd, 210 + sk), (320 + wd, 830 - sk), (320, 830), (320, 210)], 5, LT)
    st.E(320 + wd - 30, 520, 11, 11, fill=AMB)
    st.L([(320 + wd * .25, 280 + sk * .2), (320 + wd * .25, 760 - sk * .2)], 3, GH); st.L([(320 + wd * .75, 270 + sk * .8), (320 + wd * .75, 770 - sk * .8)], 3, GH)
@layout("lock")
def l_lock(u, d, P):
    c = ease(u / .8); sh = 90 * (1 - c); shake = math.sin((u - .8) * 40) * 6 * math.exp(-(u - .8) * 8) if u > .8 else 0
    return {0: T(500 + shake, 450 - sh, 250, 250, 1, NAVY, LT, 30), 1: T(500 + shake, 650, 380, 290, .12, AMB), 2: T(500 + shake, 640, 52, 52, 1, (120, 66, 10)), 3: T(500 + shake, 690, 22, 80, .4, (120, 66, 10))}
@overlay("lock")
def o_lock(st, S_, u, d, P): pass
@layout("key")
def l_key(u, d, P):
    p = ease((u - .2) / 1.0); x = lerp(180, 430, p); ins = p >= 1; q = clamp((u - 1.3) / .8)
    o = {0: T(720, 520, 250, 250, .12, TILE, AMB if ins else GH, 5), 1: T(720, 500, 44, 44, 1, AMB if ins else GH), 2: T(x - 10, 520, 124, 124, 1, NAVY, AMB, 22), 3: T(x + 140, 520, 280, 18, .5, GOLD), 4: T(x + 230, 548, 16, 50, .3, GOLD), 5: T(x + 266, 544, 16, 40, .3, GOLD)}
    for i in range(8):
        a = i * .785; r = 180 * q + 10; o[6 + i] = T(720 + math.cos(a) * (r + 40), 520 + math.sin(a) * (r + 40), 14 * (1 - q * .5) if q > 0 else 2, 14 * (1 - q * .5) if q > 0 else 2, 1, AMB)
    return o
@overlay("key")
def o_key(st, S_, u, d, P): pass
@layout("battery")
def l_battery(u, d, P):
    p = 1 - .9 * ease((u - .3) / max(.8, d - .8)); col = AMB if p > .3 else CORAL
    return {0: T(480, 510, 440, 250, .15, TILE, LT, 10), 1: T(730, 510, 40, 100, .2, LT), 2: T(285 + 195 * p, 510, 390 * p + 2, 210, .2, col)}
@overlay("battery")
def o_battery(st, S_, u, d, P): st.Poly([(520, 420), (440, 540), (495, 540), (470, 620), (565, 495), (510, 495)], (255, 255, 255))
@layout("target")
def l_target(u, d, P):
    k = clamp(back(u / .7)); q = ease((u - .5) / .5); o = {}
    for i, (r, col) in enumerate(((600, TILE), (440, (30, 50, 86)), (280, TILE), (120, AMB))): o[i] = T(500, 520, r * k + 1, r * k + 1, 1, col, AMB if i % 2 == 0 else DIM, 4)
    o[4] = T(lerp(150, 500, q), lerp(160, 520, q), 34, 34, 1, LT, None, 0); return o
@overlay("target")
def o_target(st, S_, u, d, P): pass
@layout("phone")
def l_phone(u, d, P):
    o = {0: T(500, 505, 300, 650, .12, TILE, LT, 8), 1: T(500, 505, 250, 540, .06, (10, 20, 36))}
    for i in range(5):
        y = 250 + i * 150 - (u * 120) % 150; a0, a1 = max(250, y), min(765, y + 110)
        o[2 + i] = T(500, (a0 + a1) / 2, 210, max(2, a1 - a0), .15, (30, 50, 86)) if a1 > a0 else T(500, 505, 2, 2, 1, (30, 50, 86))
    for i in range(3):
        k = clamp(back((u - .6 - i * .4) / .4)); o[7 + i] = T(670 + i * 26, 200 - i * 6, 52 * k + 1, 52 * k + 1, 1, CORAL)
    return o
@overlay("phone")
def o_phone(st, S_, u, d, P): pass
@layout("speech")
def l_speech(u, d, P):
    o = {0: T(400, 370, 500 * clamp(back((u - .2) / .5)) + 1, 180 * clamp(back((u - .2) / .5)) + 1, .4, TILE, AMB, 5), 1: T(600, 610, 500 * clamp(back((u - .8) / .5)) + 1, 180 * clamp(back((u - .8) / .5)) + 1, .4, AMB)}
    for j in range(3):
        o[2 + j] = T(340 + j * 60, 370 - 5 * math.sin(u * 6 + j), 22, 22, 1, LT if u > .5 else TILE); o[5 + j] = T(540 + j * 60, 610 - 5 * math.sin(u * 6 + j), 22, 22, 1, (60, 36, 8) if u > 1.1 else AMB)
    return o
@overlay("speech")
def o_speech(st, S_, u, d, P): pass
@layout("hourglass")
def l_hg(u, d, P):
    p = clamp(u / max(1, d - .3)) * .85
    return {0: T(500, 400 + 80 * p, 230 * (1 - p) + 20, 270 * (1 - p) + 20, .5, AMB), 1: T(500, 770 - 60 * p, 230 * p + 20, 200 * p + 20, .5, AMB), 2: T(500, 210, 320, 26, .5, LT), 3: T(500, 800, 320, 26, .5, LT), 4: T(500, 590, 6, 380 * min(1, p * 6) + 2, .5, AMB)}
@overlay("hourglass")
def o_hg(st, S_, u, d, P): st.L([(390, 224), (500, 500), (390, 790)], 8, LT); st.L([(610, 224), (500, 500), (610, 790)], 8, LT)
@layout("crowd")
def l_crowd(u, d, P):
    o = {}
    for i in range(20):
        r, c = divmod(i, 5); me = i == 8; k = clamp(back((u - i * .04) / .4)); s = 1.35 if me else 1
        o[i] = T(200 + c * 150, 330 + r * 130, 56 * s * k + 1, 56 * s * k + 1, 1, AMB if me else GH)
    return o
@overlay("crowd")
def o_crowd(st, S_, u, d, P): pass
@layout("pulse", "generic")
def l_pulse(u, d, P):
    o = {0: T(500, 520, 140 + 8 * math.sin(u * 3), 140 + 8 * math.sin(u * 3), 1, AMB)}
    for r in range(3):
        for j in range(12):
            a = u * (.5 if r % 2 else -.5) + j * .5236; rr = 130 + r * 100 + 10 * math.sin(u * 2 + j)
            o[1 + r * 12 + j] = T(500 + rr * math.cos(a), 520 + rr * math.sin(a), 14, 14, 1, LT if (j + r) % 3 == 0 else DIM)
    return o
@overlay("pulse", "generic")
def o_pulse(st, S_, u, d, P): pass
@layout("ripple")
def l_ripple(u, d, P):
    rs = sorted([((u * .45 + i / 4) % 1) for i in range(4)], reverse=True); o = {}
    for k, q in enumerate(rs):
        r = 90 + q * 330; o[k] = T(500, 520, 2 * r, 2 * r, 1, mixc((16, 32, 56), (22, 42, 72), 1 - q), mixc(AMB, (30, 50, 86), q), 5 * (1 - q) + 1)
    o[4] = T(500, 520, 120 + 10 * math.sin(u * 3), 120 + 10 * math.sin(u * 3), 1, AMB)
    for j in range(8):
        a = j * .785 + u * .3; rr = 330 + 30 * math.sin(u + j)
        o[5 + j] = T(500 + rr * math.cos(a), 520 + rr * math.sin(a), 14, 14, 1, LT if j % 2 else DIM)
    return o
@overlay("ripple")
def o_ripple(st, S_, u, d, P): pass
@layout("steps")
def l_steps(u, d, P):
    o = {}
    for i in range(5):
        q = clamp(back((u - .15 - i * .28) / .5)); h = max(8, (i + 1) * 105 * q)
        o[i] = T(215 + i * 142, 840 - h / 2, 138, h, .08, AMB if i == 4 else TILE, GOLD if i == 4 else DIM, 4)
    p = clamp((u - .5) / max(1, d - 1.0)) * 4; i0 = min(3, int(p)); f = p - i0
    hop = math.sin(math.pi * f) * 70
    x = lerp(215 + i0 * 142, 215 + (i0 + 1) * 142, ease(f)); top = lambda i: 840 - (i + 1) * 105
    y = lerp(top(i0), top(i0 + 1), ease(f)) - 36 - hop
    o[5] = T(x, y, 44, 44, 1, LT, AMB, 4)
    return o
@overlay("steps")
def o_steps(st, S_, u, d, P): pass
def heart_pts(cx, cy, k):
    pts = []
    for i in range(48):
        t = i / 48 * 6.2832; x = 16 * math.sin(t) ** 3; y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((cx + x * k, cy + y * k))
    return pts
@layout("couple")
def l_couple(u, d, P):
    g = lerp(380, 250, ease((u - .3) / max(1, d - 1)))
    o = {}
    for n, (sg, col) in enumerate(((-1, AMB), (1, LT))):
        x = 500 + sg * g / 2 * 1.0; k = clamp(back((u - n * .25) / .6)) + .001
        o[n * 2] = T(x, 470, 120 * k, 120 * k, 1, col); o[n * 2 + 1] = T(x, 700, 190 * k, 260 * k, .5, mixc(col, (16, 32, 56), .15))
    for j in range(6): o[4 + j] = T(500 + (j - 2.5) * 70, 860, 10, 10, 1, GH)
    return o
@overlay("couple")
def o_couple(st, S_, u, d, P):
    k = clamp(back((u - .9) / .6)) * (1 + .07 * abs(math.sin(u * 4))); st.Poly(heart_pts(500, 330, 7.5 * k), CORAL if False else (232, 100, 96))
@layout("shield")
def l_shield(u, d, P):
    o = {0: T(500, 540, 560, 560, 1, NAVY, mixc((54, 72, 106), AMB, .6), 4)}
    for i in range(5):
        q = clamp(((u * .7 + i / 5) % 1) / .75); x = lerp(960, 640, ease(q)) if q < 1 else 640; y = 300 + i * 105
        o[1 + i] = T(x, y, 90 if q < 1 else 4, 14, .5, CORAL if q < 1 else GH)
    return o
@overlay("shield")
def o_shield(st, S_, u, d, P):
    k = clamp(back(u / .7)); cx, cy = 500, 540
    pts = [(500, 250), (700, 310), (685, 520), (600, 690), (500, 770), (400, 690), (315, 520), (300, 310)]
    pp = [(cx + (x - cx) * k, cy + (y - cy) * k) for x, y in pts]; st.Poly(pp, TILE); st.L(pp + [pp[0]], 12, AMB, glow=True)
    st.L([(430, 520), (485, 585), (580, 450)], 20 * k, LT)
@layout("brain")
def l_brain(u, d, P):
    k = 1 + .02 * math.sin(u * 3); o = {0: T(425, 480, 320 * k, 300 * k, 1, TILE, AMB, 6), 1: T(575, 480, 320 * k, 300 * k, 1, TILE, AMB, 6), 2: T(500, 700, 70, 120, .4, DIM)}
    rnd = random.Random(3)
    for i in range(10):
        x = 370 + rnd.random() * 260; y = 380 + rnd.random() * 200; on = math.sin(u * 4 + i * 1.7) > .2
        o[3 + i] = T(x, y, 22 if on else 10, 22 if on else 10, 1, LT if on else GH)
    return o
@overlay("brain")
def o_brain(st, S_, u, d, P):
    st.L([(500, 340), (500, 620)], 5, AMB)
    for dx in (-1, 1):
        for j in range(4):
            y = 400 + j * 55; st.L([(500 + dx * 20 + dx * i * 12, y + 12 * math.sin(i * 1.5 + u * 2)) for i in range(11)], 5, DIM)
@layout("price")
def l_price(u, d, P):
    k = clamp(back(u / .6)) + .001; sw = math.sin(u * 2) * 8
    o = {0: T(500 + sw, 540, 460 * k, 270 * k, .3, AMB, GOLD, 4), 1: T(330 + sw, 540, 46 * k, 46 * k, 1, NAVY), 2: T(500, 300, 8, 150 * k, .5, DIM)}
    for i in range(5):
        q = (u * .4 + i / 5) % 1; o[3 + i] = T(260 + i * 120, 860 - q * 160, 30 * (1 - q) + 2, 24 * (1 - q) + 2, 1, GOLD)
    return o
@overlay("price")
def o_price(st, S_, u, d, P):
    v = int(lerp(100, 40, ease((u - .4) / max(1, d - 1)))) if P.get("drop", True) else 100
    st.Tx(540, 540, f"${v}", 130, (60, 36, 8), "xb"); st.L([(690, 440), (770, 640)], 10, CORAL) if u > .4 else None
@layout("timepass")
def l_timepass(u, d, P):
    p = clamp((u - .3) / max(1, d - .8)) * 11; o = {}
    for i in range(12):
        past = i < int(p); cur = i == int(p)
        o[i] = T(150 + i * 64, 560 + 0 * i, 54 if cur else 38, 54 if cur else 38, 1, LT if cur else (GH if past else AMB), None)
    o[12] = T(150 + p * 64, 470, 18, 70, .5, AMB)
    for j in range(6): o[13 + j] = T(180 + j * 130, 260 + 30 * math.sin(u + j), 12, 12, 1, GH)
    return o
@overlay("timepass")
def o_timepass(st, S_, u, d, P): st.L([(110, 640), (890, 640)], 4, DIM); st.Tx(500, 760, "TIME", 40, DIM, "md")
@layout("mask")
def l_mask(u, d, P):
    o = {0: T(500, 520, 380, 520, 1, TILE, LT, 8), 1: T(430, 450, 36, 36, 1, LT), 2: T(570, 450, 36, 36, 1, LT), 3: T(500, 640, 110, 12, .5, LT)}
    for i in range(5): o[4 + i] = T(200 + i * 150, 870 - ((u * .3 + i / 5) % 1) * 120, 10, 10, 1, GH)
    return o
@overlay("mask")
def o_mask(st, S_, u, d, P):
    k = ease((u - .4) / 1.0); sl = 1 - abs(math.sin(u * .9)) * .0
    pts = [(500, 270)] + [(500 + 190 * math.sin(i / 14 * 3.14159) * (1 + 0), 520 - 260 * math.cos(i / 14 * 3.14159)) for i in range(15)] + [(500, 780)]
    off = (1 - k) * 260; pp = [(x + off, y) for x, y in pts]
    st.Poly(pp, AMB); st.L(pp, 6, GOLD); st.L([(560 + off, 450), (620 + off, 440)], 12, NAVY); st.L([(560 + off, 640), (630 + off, 620)], 10, NAVY)
# ---------------- compose ----------------
MORPH = 1.0
def scene_of(t):
    i = 0
    for j in range(len(A)):
        if t >= A[j]: i = j
    return i
def end_of(i): return A[i + 1] if i + 1 < len(A) else DUR
def targets(j, u, d):
    pl = PLAN[j]; o = LAY[pl["layout"]](u, d, pl.get("P", {}))
    return [o.get(i) or dust(i, u) for i in range(N)]
def states(t):
    j = scene_of(t); u = t - A[j]; d = end_of(j) - A[j]; cur = targets(j, u, d)
    if j == 0 or u >= MORPH + .35: return j, cur
    dp = end_of(j - 1) - A[j - 1]; prev = targets(j - 1, dp + u, dp + 5)
    out = []
    for i in range(N):
        k = (u - i * .009) / MORPH; kp = clamp(back(k)); kc = ease(k)
        p, c = prev[i], cur[i]
        x = tuple(lerp(p[m], c[m], kp) for m in range(4)); rad = lerp(p[4], c[4], kc)
        fo = lambda a, b, ka: mixc(a, b, ka)
        po = p[5] if p[6] is None else p[6]; co = c[5] if c[6] is None else c[6]
        out.append((x[0], x[1], max(1, x[2]), max(1, x[3]), rad, fo(p[5], c[5], kc), fo(po, co, kc), lerp(p[7], c[7], kc), lerp(p[8], c[8], kc)))
    return j, out
def draw_tokens(st, S_):
    bgc = (12, 26, 46)
    for (x, y, w, h, rad, fill, out, ow, a) in S_:
        if w < 1.5 and h < 1.5: continue
        f = mixc(bgc, fill, clamp(a)); o = mixc(bgc, out, clamp(a)) if out else None
        ow = min(ow, max(0, min(w, h) / 2 - 1.5)); r = min(w, h) / 2 * rad; 
        try: st.R(x - w / 2, y - h / 2, x + w / 2, y + h / 2, r, fill=f, out=o if ow > .3 else None, w=ow)
        except ValueError:
            try: st.R(x - w / 2, y - h / 2, x + w / 2, y + h / 2, 0, fill=f)
            except ValueError: pass
def layer(fn, S_, u, d, P, alpha):
    st = St(); fn(st, S_, u, d, P); im = finish(st)
    if alpha < 1: im.putalpha(ImageChops.multiply(im.getchannel("A"), Image.new("L", im.size, int(255 * clamp(alpha)))))
    return im
def run_stage(t):
    j, S_ = states(t); u = t - A[j]; d = end_of(j) - A[j]; pl = PLAN[j]; P = pl.get("P", {})
    base = Image.new("RGBA", (1000 * S, 1000 * S), (0, 0, 0, 0))
    # overlapping handover: the outgoing strokes fade out while the incoming ones are already fading in,
    # so there is never a frame with nothing on the stage
    fade_in = ease(u / .28) if j > 0 else ease(u / .4)
    ims = []
    if j > 0 and u < .42:
        pp = PLAN[j - 1]; dp = end_of(j - 1) - A[j - 1]
        if pp["layout"] != pl["layout"] or pp.get("P") != P: ims.append(layer(OV[pp["layout"]], S_, dp + u, dp + 5, pp.get("P", {}), 1 - ease(u / .42)))
    if fade_in > 0: ims.append(layer(OV[pl["layout"]], S_, u, d, P, fade_in))
    under = pl["layout"] in ("curve", "curve_counter")
    if under:
        for im in ims: base.alpha_composite(im)
    st = St(); draw_tokens(st, S_); base.alpha_composite(finish(st))
    if not under:
        for im in ims: base.alpha_composite(im)
    return base.resize((1240, 1240), Image.LANCZOS)
def frame(t):
    im = R.backdrop(t).convert("RGBA"); i = scene_of(t)
    stg = run_stage(t); tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0)); tmp.paste(stg, (-80, 250), stg); im.alpha_composite(tmp)
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0)); od = R.ImageDraw.Draw(ov)
    od.rounded_rectangle([90, 96, 990, 102], radius=3, fill=(255, 255, 255, 34)); pw = int(900 * clamp(t / DUR))
    if pw > 6: od.rounded_rectangle([90, 96, 90 + pw, 102], radius=3, fill=(*AMB, 255))
    u = t - A[i]; HT = .34
    heads = [(i, ease(u / (HT * .45)) if i > 0 else 1.0, 0)]
    if i > 0 and u < HT: heads = [(i - 1, 1 - ease(u / (HT * .34)), -1), (i, ease((u - HT * .10) / (HT * .55)), 1)]
    for (j, al, sg) in heads:
        a = int(255 * clamp(al)); off = int(sg * 24 * (1 - al) * (1 if sg > 0 else -1) * -1) if sg else 0
        spaced(od, W // 2, 196 + off, PLAN[j]["kicker"], font(26, "md"), (*AMB, a), 7); spaced(od, W // 2, 262 + off, PLAN[j]["label"], font(66, "bd"), (*LT, a), -1.5)
    fc = font(58, "sb")
    def chunks(sen):
        ch = [[]]
        for w in sen["words"]:
            if len(ch[-1]) >= 4 or (ch[-1] and ch[-1][-1][2].endswith(",")) or (ch[-1] and fc.getlength(" ".join(x[2] for x in ch[-1] + [w])) > 860): ch.append([])
            ch[-1].append(w)
        return ch
    def paint(c, k0, mul=1.0, live=True):
        x = W // 2 - fc.getlength(" ".join(x[2] for x in c)) / 2; yy = 1600 + int((1 - eo(k0)) * 14)
        for w in c:
            spoken = t >= w[0] - .02; isnow = live and spoken and t <= w[1] + .12
            col = AMB if isnow else (LT if spoken else (150, 162, 186)); al = int(255 * k0 * (1.0 if spoken else .55) * mul)
            od.text((x + 2, yy + 3), w[2], font=fc, fill=(0, 0, 0, int(150 * k0 * mul)), anchor="lm"); od.text((x, yy), w[2], font=fc, fill=(*col, al), anchor="lm"); x += fc.getlength(w[2] + " ")
    # caption handover: the old line fades out under the new one instead of disappearing first
    if i > 0 and u < .17:
        prev = chunks(SEN[i - 1])[-1]; paint(prev, 1.0, 1 - ease(u / .17), False)
    ch = chunks(SEN[i]); cur = None
    for c in ch:
        if t >= c[0][0] - .05: cur = c
    if cur is not None: paint(cur, clamp((t - cur[0][0] + .05) / .12))
    im = Image.alpha_composite(im, ov).convert("RGB"); fo = ease((t - (DUR - 1.0)) / 1.0)
    if fo > 0: im = Image.blend(im, Image.new("RGB", (W, H), (4, 6, 14)), fo)
    return im
if __name__ == "__main__":
    out = sys.argv[1]; n = int(DUR * FPS); os.makedirs("f", exist_ok=True)
    a = int(sys.argv[2]) if len(sys.argv) > 2 else 0; b = int(sys.argv[3]) if len(sys.argv) > 3 else n
    for k in range(a, min(b, n)):
        p = f"f/f{k:04d}.png"
        if not os.path.exists(p): frame(k / FPS).save(p, compress_level=1)
    if len(os.listdir("f")) >= n and len(sys.argv) <= 2: R.mux(out)
