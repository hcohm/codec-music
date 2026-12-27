#!/usr/bin/env python3
"""Talking codecs: speech with no recording in it. Stdlib only.

A voice is a buzz (or a hiss) ringing through a mouth. Audio formats already contain the mouth: it is the predictor.

FLAC   pulses: one frame per buzz of the vocal cords. The warm-up samples are the buzz, the predictor is the mouth,
               and the corrections are all zero.
       loops:  one frame per vowel. The 32-tap predictor repeats one cycle of the voice for as long as needed.
Opus   talk:   Opus has a speech codec inside (SILK). This writes its settings by hand: mouth, pitch, loudness, and
               one pulse per buzz. The hiss is free, because the decoder makes its own noise.

    python3 speech.py                        writes the gallery pieces
    python3 speech.py "any English text"     writes speech.flac and speech.opus (downloads CMUdict, 3.5 MB, once)
"""
import cmath, math, pathlib, random, re, sys, urllib.request

import codecmusic
from codecmusic import SILENCE, crc, ogg_opus, pack, toc_duration

# ---------------------------------------------------------------- the voice (set by hand, checked by a speech recogniser)

# F1 F2 F3 (the three mouth resonances, in Hz), then milliseconds. Two sets = a glide.
VOWEL = {'IY': [(290, 2250, 2950), 120],
         'IH': [(410, 1950, 2550), 85],
         'EH': [(560, 1800, 2500), 100],
         'AE': [(690, 1700, 2430), 140],
         'AA': [(740, 1120, 2450), 140],
         'AO': [(590, 860, 2430), 140],
         'UH': [(450, 1050, 2250), 90],
         'UW': [(320, 950, 2250), 125],
         'AH': [(630, 1220, 2480), 85],
         'ER': [(470, 1300, 1640), 130],
         'EY': [(490, 1880, 2520), (330, 2200, 2750), 150],
         'AY': [(730, 1200, 2450), (400, 2000, 2600), 170],
         'OW': [(560, 1000, 2400), (370, 820, 2350), 150],
         'AW': [(740, 1250, 2450), (430, 900, 2350), 180],
         'OY': [(560, 850, 2400), (390, 1950, 2550), 190]}
# resonances, milliseconds, voicing
SONOR = {'W': [(300, 650, 2200), 65, 0.6],
         'Y': [(270, 2200, 2950), 60, 0.6],
         'R': [(330, 1100, 1480), 70, 0.7],
         'L': [(350, 1050, 2750), 65, 0.6],
         'M': [(260, 1000, 2150), 70, 0.4],
         'N': [(260, 1500, 2550), 65, 0.4],
         'NG': [(260, 2050, 2650), 75, 0.4]}
# [noise bands (centre, width, level)], milliseconds, voicing
FRIC = {'S': [[(4600, 700, 1.0)], 110, 0],
        'Z': [[(4600, 700, 0.5)], 80, 0.3],
        'SH': [[(2500, 400, 0.9), (3500, 600, 0.6)], 110, 0],
        'ZH': [[(2500, 400, 0.5), (3500, 600, 0.3)], 80, 0.3],
        'F': [[(1500, 3000, 0.06), (4500, 1500, 0.1)], 100, 0],
        'V': [[(1500, 3000, 0.03), (4500, 1500, 0.05)], 60, 0.35],
        'TH': [[(1600, 2500, 0.05), (4800, 800, 0.12)], 90, 0],
        'DH': [[(1600, 2500, 0.02), (4800, 800, 0.03)], 45, 0.4]}
# where the mouth is during a consonant
LOCUS = {'B': (250, 900, 2250),
         'D': (280, 1750, 2650),
         'G': (260, 0, 2300),
         'S': (320, 1650, 2600),
         'Z': (300, 1650, 2600),
         'SH': (320, 1900, 2550),
         'ZH': (300, 1900, 2550),
         'F': (330, 1000, 2250),
         'V': (300, 1000, 2250),
         'TH': (330, 1400, 2600),
         'DH': (300, 1400, 2600)}
# the pop when a stop opens; centre 0 = follow the vowel
BURST = {'B': [(700, 700, 0.12)], 'D': [(4200, 1000, 0.8)], 'G': [(0, 350, 0.7)]}
STOP = {"P": "B", "B": "B", "T": "D", "D": "D", "K": "G", "G": "G"}
# resonance widths, upper resonances
BW = (70, 95, 140, 220, 300)
UPPER = (3400, 4400)
EVEN, TILT, SPAN, BREATH, CLOSURE, SPEED = 0.600, 0.880, 40, 1.000, 1.000, 1.008


def track(phones, f0=115, melody=None):
    """ARPAbet phonemes, "|" = pause -> one mouth position per millisecond.
    melody: [(hz, seconds)] per vowel; each vowel then lasts until the next one is due."""
    toks = [t for p in phones for t in {"CH": ["T'", "SH"], "JH": ["D'", "ZH"]}.get(p, [p])]
    base = [t.rstrip("012'") for t in toks] + ["|"]
    ringing = lambda i: next((b for b in base[i + 1:] if b in VOWEL or b in SONOR), None)
    place = lambda b: (VOWEL.get(b) or SONOR.get(b))[0] if b else (500, 1500, 2500)
    seg = []                                # [ms, resonances, voicing, noise bands, breath, token, note]
    note = None; notes = iter(melody or [])
    for i, t in enumerate(toks):
        b, stress, last = base[i], t[-1], base[i + 1] == "|"
        if t == "|":
            seg.append([130, seg[-1][1] if seg else (500, 1500, 2500), 0, [], 0, t])
        elif b in VOWEL:
            *rows, ms = ([(500, 1400, 2450)], 60) if t == "AH0" else VOWEL[b]
            if t == "AH0": rows = rows[0]
            ms *= {"1": 1.15, "0": .8}.get(stress, 1) * (1.35 if last else 1)
            av = .75 if stress == "0" else 1
            if melody: note = next(notes)
            seg += [[ms / len(rows), r, av * (.8 if k else 1), [], 0, t] for k, r in enumerate(rows)]
        elif b in SONOR:
            f, ms, av = SONOR[b]
            seg.append([ms * (1.3 if last else 1), f, av, [], 0, t])
        elif b == "HH":
            seg.append([70, place(ringing(i)), 0, [], .5 * BREATH, t])
        elif b in FRIC:
            bands, ms, av = FRIC[b]
            seg.append([ms * (.8 if i and toks[i - 1][-1] == "'" else 1), LOCUS[b], av, bands, 0, t])
        elif b in STOP:
            spot, voiced = STOP[b], b in "BDG"
            f = list(LOCUS[spot])
            if spot == "G": f[1] = min(2300, max(1100, place(None if last else ringing(i))[1] * 1.1 + 150))
            seg.append([(45 if voiced else 60) * CLOSURE, f, .12 if voiced else 0, [], 0, t])
            if t[-1] != "'":
                pop = [(c or f[1] * 1.05, w, a) for c, w, a in BURST[spot]]
                seg.append([12 if voiced else 18, f, .3 if voiced else 0, pop, 0, t])
                if not voiced and (not i or base[i - 1] != "S") and (base[i + 1] in VOWEL or base[i + 1] in SONOR):
                    seg.append([35, [(x + y) / 2 for x, y in zip(f, place(base[i + 1]))], 0, [], .4 * BREATH, t])
        else:
            raise ValueError(f"not a phoneme: {t}")
        for s in seg:
            if len(s) == 6: s[0] /= SPEED; s.append(note)
    if melody:                              # stretch each vowel so the next one starts on its beat
        is_vowel = lambda s: s[5].rstrip("012") in VOWEL
        starts = [k for k, s in enumerate(seg) if is_vowel(s) and not (k and is_vowel(seg[k - 1]) and seg[k - 1][6] is s[6])]
        for k, end in zip(starts, starts[1:] + [len(seg)]):
            mine = [s for s in seg[k:end] if is_vowel(s)]
            spare = seg[k][6][1] * 1000 - sum(s[0] for s in seg[k:end] if not is_vowel(s))
            total = sum(s[0] for s in mine)
            for j, s in enumerate(mine): s[0] = max(40, spare) * (s[0] / total if len(mine) == 1 else (.8, .2)[j])
    edges, t0 = [], 0
    for s in seg: edges.append((t0, t0 + s[0])); t0 += s[0]
    out, k = [], 0
    for ms in range(int(t0)):
        while ms >= edges[k][1]: k += 1
        a, b = edges[k]; s = seg[k]; F = list(s[1])
        for other, d in (k - 1, ms - a), (k + 1, b - ms):      # glide toward the neighbours
            if 0 <= other < len(seg) and "|" not in (seg[other][5], s[5]):
                span = min(s[0] / 2, SPAN * 1.5 if seg[other][5] == s[5] else SPAN)
                if d < span: F = [x + (y - x) * .5 * (1 - d / span) for x, y in zip(F, seg[other][1])]
        hz = s[6][0] * (1 + .012 * math.sin(ms * .035)) if s[6] else f0 * (1.08 - .22 * ms / t0) + 14 * (s[5][-1] == "1")
        out.append({"F": F, "av": s[2], "bands": s[3], "asp": s[4], "f0": hz})
    for key, n in ("av", 6), ("f0", 20 if melody else 40):     # nothing in a throat jumps
        c = [0]
        for o in out: c.append(c[-1] + o[key])
        for i, o in enumerate(out):
            a, b = max(0, i - n), min(len(out), i + n + 1)
            o[key] = (c[b] - c[a]) / (b - a)
    return out


def mouth(F, rate):
    """Resonances -> predictor weights and input gain."""
    poly, gain = [1.0, -TILT], 1 - TILT                     # one weight for the dull tilt of the vocal cords
    for hz, bw in zip([f for f in (*F, *UPPER) if f < rate * .48], BW):
        r, w = math.exp(-math.pi * bw / rate), 2 * math.pi * hz / rate
        q = [1, -2 * r * math.cos(w), r * r]
        gain *= sum(q)
        poly = [sum(poly[j] * q[i - j] for j in range(len(poly)) if 0 <= i - j < 3) for i in range(len(poly) + 2)]
    c = [-x for x in poly[1:]]
    return c, gain * math.sqrt(sum(abs(response(c, gain, k * 120, rate)) ** 2 for k in range(1, 28))) ** -EVEN


def response(c, gain, hz, rate):
    z = cmath.exp(-2j * math.pi * hz / rate)
    s = 0
    for x in reversed(c): s = (s + x) * z
    return gain / (1 - s)


def hiss(p, hz, tone):
    """Noise level at a frequency. tone = how loudly the mouth rings there."""
    return sum(a * math.exp(-((hz - c) / w) ** 2) for c, w, a in p["bands"]) + p["asp"] * tone * (.3 + hz / 1500)


# ---------------------------------------------------------------- FLAC

def number(n):
    """FLAC's UTF-8-like integer."""
    if n < 128: return bytes([n])
    out, lead = [], 0x3F
    while n > lead: out.append(0x80 | n & 63); n >>= 6; lead >>= 1
    return bytes([0xFE ^ lead << 1 | n] + out[::-1])


def flac(rate, bps, frames, midside=False):
    """frames: [(samples, [channel, ...])], where a channel is (warm-up, weights, shift), or None for silence."""
    sizes, ch = [n for n, _ in frames], len(frames[0][1])
    out = b"fLaC\x80\0\0\x22" + pack([(min(sizes), 16), (max(sizes), 16), (0, 48), (rate, 20), (ch - 1, 3),
                                      (bps - 1, 5), (sum(sizes), 36), (0, 128)])
    at = 0
    for n, channels in frames:
        head = pack([(0xFFF9, 16), (6 if n <= 256 else 7, 4), (0, 4), (0b1010 if midside else ch - 1, 4), (0, 4)])
        head += number(at) + (n - 1).to_bytes(1 if n <= 256 else 2, "big")
        bits = []
        for i, c in enumerate(channels):
            depth = bps + (midside and i == 1)
            bits += codecmusic.lpc(*c)(depth) if c else [(0, 8), (0, depth)]
        body = head + bytes([crc(head, 7, 8)]) + pack(bits)
        out += body + crc(body, 0x8005, 16).to_bytes(2, "big")
        at += n
    return out


def cycle(size, level, rate, rnd):
    """One loop of noise with the given spectrum."""
    out = [0.0] * size
    for k in range(1, size // 2 + 1):
        m, ph = level(k * rate / size), rnd.uniform(0, 2 * math.pi)
        for i in range(size): out[i] += m * math.cos(2 * math.pi * k * i / size + ph)
    return out


def pulses(tr, rate=10000, bps=10, loud=2.2):
    """One frame per buzz. The warm-up carries the ringing over from the frame before, so nothing needs correcting."""
    rnd, top, frames, past, pos = random.Random(1), 2 ** (bps - 1) - 1, [], [0] * 32, 0
    while pos * 1000 < len(tr) * rate:
        p = tr[pos * 1000 // rate]
        c, gain = mouth(p["F"], rate)
        n, sub = 96, None
        if p["av"] > .05:
            n, shift = round(rate / p["f0"] * rnd.uniform(.99, 1.01)), 15
            while max(map(abs, c)) * 2 ** shift >= 2047: shift -= 1
            q, x = [round(v * 2 ** shift) for v in c], list(past)
            for i in range(len(q)):
                e = p["av"] * gain * loud * top * 4 * (not i) + rnd.gauss(0, .1) * loud * top * sum(b[2] for b in p["bands"])
                x.append(max(-top, min(top, (sum(a * x[-1 - k] for k, a in enumerate(q)) >> shift) + round(e))))
            sub = x[-len(q):], q, shift
        elif p["bands"] or p["asp"]:
            wave = cycle(32, lambda hz: hiss(p, hz, abs(response(c, gain, hz, rate))) * (1.4 if p["asp"] else 1), rate, rnd)
            sub = [max(-top, min(top, round(v * loud * top * .136))) for v in wave], [0] * 31 + [rnd.choice((1, -1))], 0
        past = [0] * 32
        if sub:
            y = list(sub[0])
            while len(y) < n: y.append(sum(a * y[-1 - k] for k, a in enumerate(sub[1])) >> sub[2])
            if max(map(abs, y)) > top * .8: return pulses(tr, rate, bps, loud * .9)
            past = (past + y)[-32:]
        if not sub and frames and frames[-1][1] == [None]: frames[-1] = (frames[-1][0] + n, [None])
        else: frames.append((n, [sub]))
        pos += n
    return flac(rate, bps, frames)


def loops(tr, rate=8000, bps=10, loud=.6):
    """32 weights reach 32 samples back, which is too short for a low voice. So mid repeats the odd overtones
    (x[n] = -x[n-P]) and side the even ones (x[n] = x[n-P]), and together they make a cycle of 2P samples."""
    rnd, top, frames, pos, held = random.Random(1), 2 ** (bps - 1) - 1, [], 0, None
    repeat = lambda wave, sign, k: ([round(v * k) for v in wave], [0] * (len(wave) - 1) + [sign], 0)
    while pos * 1000 < len(tr) * rate:
        p = tr[pos * 1000 // rate]
        c, gain = mouth(p["F"], rate)
        if p["av"] > .05:
            P = max(16, min(32, round(rate / p["f0"] / 2)))
            n, wave, h = 2 * P, [0.0] * 2 * P, [response(c, gain, k * rate / 2 / P, rate) * p["av"] for k in range(1, P)]
            far = sum(abs(a - b) ** 2 for a, b in zip(h, held or [])) / sum(abs(a) ** 2 for a in h)
            if held and len(held) == len(h) and far < .03 and not p["bands"] and frames[-1][0] < 8 * n:
                frames[-1] = (frames[-1][0] + n, frames[-1][1]); pos += n; continue
            held = None if p["bands"] else h
            for k, v in enumerate(h, 1):
                v = v * loud * top * .55 + hiss(p, k * rate / n, 0) * top * .1 * cmath.exp(1j * rnd.uniform(0, 6.283))
                for i in range(n): wave[i] += (v * cmath.exp(2j * math.pi * k * i / n)).real
            fit = min(1, top * .8 / max(map(abs, wave)))
            subs = [repeat([(wave[i] - wave[i + P]) / 2 for i in range(P)], -1, fit),
                    repeat([(wave[i] + wave[i + P]) / 2 for i in range(P)], 1, fit * 2)]
        else:
            held, n, subs = None, 112, [None, None]
            if p["bands"] or p["asp"]:      # two loops of different length take 899 samples to repeat
                level = lambda hz: hiss(p, min(4700, hz * 1.12), abs(response(c, gain, hz, rate))) * (1.4 if p["asp"] else 1)
                a, b = (cycle(P, level, rate, rnd) for P in (31, 29))
                fit = min(loud * top * .112, (top - 2) / 2 / max(map(abs, a + b)))
                subs = [repeat(a, 1, fit), repeat(b, 1, fit * 2)]
        if subs == [None, None] and frames and frames[-1][1] == subs: frames[-1] = (frames[-1][0] + n, subs)
        else: frames.append((n, subs))
        pos += n
    return flac(rate, bps, frames, midside=True)


# ---------------------------------------------------------------- Opus: probabilities from RFC 6716 s4.2.7 (medium band)

TYPE = [[26, 230, 0, 0, 0, 0], [0, 0, 24, 74, 148, 10]]
GAIN_HIGH = [[32, 112, 68, 29, 12, 1, 1, 1], [2, 17, 45, 60, 62, 47, 19, 4], [1, 3, 26, 71, 94, 50, 9, 2]]
GAIN_STEP = [6, 5, 11, 31, 132, 21, 8, 4, 3, 2, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
    1, 1, 1, 1, 1]
LSF1 = [[44, 34, 30, 19, 21, 12, 11, 3, 3, 2, 16, 2, 2, 1, 5, 2, 1, 3, 3, 1, 1, 2, 2, 2, 3, 1, 9, 9, 2, 7, 2, 1], [1, 10,
    1, 8, 3, 8, 8, 14, 13, 14, 1, 14, 12, 13, 11, 11, 12, 11, 10, 10, 11, 8, 9, 8, 7, 8, 1, 1, 6, 1, 6, 5]]
LSF2 = {"a":[1, 1, 1, 15, 224, 11, 1, 1, 1], "b":[1, 1, 2, 34, 183, 32, 1, 1, 1], "c":[1, 1, 4, 42, 149, 55, 2, 1, 1],
    "d":[1, 1, 8, 52, 123, 61, 8, 1, 1], "e":[1, 3, 16, 53, 101, 74, 6, 1, 1], "f":[1, 3, 17, 55, 90, 73, 15, 1,
    1], "g":[1, 7, 24, 53, 74, 67, 26, 3, 1], "h":[1, 1, 18, 63, 78, 58, 30, 6, 1]}
LSF_MORE = [156, 60, 24, 9, 4, 2, 1]
BLEND = [13, 22, 29, 11, 181]
LAG_HIGH = [3, 3, 6, 11, 21, 30, 32, 19, 11, 10, 12, 13, 13, 12, 11, 9, 8, 7, 6, 4, 2, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1]
LAG_LOW = [43, 42, 43, 43, 42, 43]
LAG_STEP = [46, 2, 2, 3, 4, 6, 10, 15, 26, 38, 30, 22, 15, 10, 7, 6, 4, 4, 2, 2, 2]
CONTOUR = [33, 22, 18, 16, 15, 14, 14, 13, 13, 10, 9, 9, 8, 6, 6, 6, 5, 4, 4, 4, 3, 3, 3, 2, 2, 2, 2, 2, 2, 2, 1, 1, 1, 1]
PERIODICITY = [77, 80, 99]
LTP = [185, 15, 13, 13, 9, 9, 6, 6]
RATE = [[15, 51, 12, 46, 45, 13, 33, 27, 14], [33, 30, 36, 17, 34, 49, 18, 21, 18]]
COUNT = [[131, 74, 25, 8, 3, 3, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1], [58, 93, 60, 23, 7, 3, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1,
    1, 1], [43, 51, 46, 33, 24, 16, 11, 8, 6, 3, 3, 3, 2, 1, 1, 2, 1, 2], [17, 52, 71, 57, 31, 12, 5, 1, 1, 1, 1,
    1, 1, 1, 1, 1, 1, 1], [6, 21, 41, 53, 49, 35, 21, 11, 6, 3, 2, 2, 1, 1, 1, 1, 1, 1], [7, 14, 22, 28, 29, 28,
    25, 20, 17, 13, 11, 9, 7, 5, 4, 4, 3, 10], [2, 5, 14, 29, 42, 46, 41, 31, 19, 11, 6, 3, 2, 1, 1, 1, 1, 1], [1,
    2, 4, 10, 19, 29, 35, 37, 34, 28, 20, 14, 8, 5, 4, 2, 2, 2], [1, 2, 2, 5, 9, 14, 20, 24, 27, 28, 26, 23, 20,
    15, 11, 8, 6, 15]]
SPLIT16 = [[126, 130], [56, 142, 58], [25, 101, 104, 26], [12, 60, 108, 64, 12], [7, 35, 84, 87, 37, 6], [4, 20, 59, 86, 63,
    21, 3], [3, 12, 38, 72, 75, 42, 12, 2], [2, 8, 25, 54, 73, 59, 27, 7, 1], [2, 5, 17, 39, 63, 65, 42, 18, 4,
    1], [1, 4, 12, 28, 49, 63, 54, 30, 11, 3, 1], [1, 4, 8, 20, 37, 55, 57, 41, 22, 8, 2, 1], [1, 3, 7, 15, 28,
    44, 53, 48, 33, 16, 6, 1, 1], [1, 2, 6, 12, 21, 35, 47, 48, 40, 25, 12, 5, 1, 1], [1, 1, 4, 10, 17, 27, 37,
    47, 43, 33, 21, 9, 4, 1, 1], [1, 1, 1, 8, 14, 22, 33, 40, 43, 38, 28, 16, 8, 1, 1, 1], [1, 1, 1, 1, 13, 18,
    27, 36, 41, 41, 34, 24, 14, 1, 1, 1, 1]]
SPLIT8 = [[127, 129], [53, 149, 54], [22, 105, 106, 23], [11, 61, 111, 63, 10], [6, 35, 86, 88, 36, 5], [4, 20, 59, 87, 62,
    21, 3], [3, 13, 40, 71, 73, 41, 13, 2], [3, 9, 27, 53, 70, 56, 28, 9, 1], [3, 8, 19, 37, 57, 61, 44, 20, 6,
    1], [3, 7, 15, 28, 44, 54, 49, 33, 17, 5, 1], [1, 7, 13, 22, 34, 46, 48, 38, 28, 14, 4, 1], [1, 1, 11, 22, 27,
    35, 42, 47, 33, 25, 10, 1, 1], [1, 1, 6, 14, 26, 37, 43, 43, 37, 26, 14, 6, 1, 1], [1, 1, 4, 10, 20, 31, 40,
    42, 40, 31, 20, 10, 4, 1, 1], [1, 1, 3, 8, 16, 26, 35, 38, 38, 35, 26, 16, 8, 3, 1, 1], [1, 1, 2, 6, 12, 21,
    30, 36, 38, 36, 30, 21, 12, 6, 2, 1, 1]]
SPLIT4 = [[127, 129], [49, 157, 50], [20, 107, 109, 20], [11, 60, 113, 62, 10], [7, 36, 84, 87, 36, 6], [6, 24, 57, 82, 60,
    23, 4], [5, 18, 39, 64, 68, 42, 16, 4], [6, 14, 29, 47, 61, 52, 30, 14, 3], [1, 15, 23, 35, 51, 50, 40, 30,
    10, 1], [1, 1, 21, 32, 42, 52, 46, 41, 18, 1, 1], [1, 6, 16, 27, 36, 42, 42, 36, 27, 16, 6, 1], [1, 5, 12, 21,
    31, 38, 40, 38, 31, 21, 12, 5, 1], [1, 3, 9, 17, 26, 34, 38, 38, 34, 26, 17, 9, 3, 1], [1, 3, 7, 14, 22, 29,
    34, 36, 34, 29, 22, 14, 7, 3, 1], [1, 2, 5, 11, 18, 25, 31, 35, 35, 31, 25, 18, 11, 5, 2, 1], [1, 1, 4, 9, 15,
    21, 28, 32, 34, 32, 28, 21, 15, 9, 4, 1, 1]]
SPLIT2 = [[128, 128], [42, 172, 42], [21, 107, 107, 21], [12, 60, 112, 61, 11], [8, 34, 86, 86, 35, 7], [8, 23, 55, 90, 55,
    20, 5], [5, 15, 38, 72, 72, 36, 15, 3], [6, 12, 27, 52, 77, 47, 20, 10, 5], [6, 19, 28, 35, 40, 40, 35, 28,
    19, 6], [4, 14, 22, 31, 37, 40, 37, 31, 22, 14, 4], [3, 10, 18, 26, 33, 38, 38, 33, 26, 18, 10, 3], [2, 8, 13,
    21, 29, 36, 38, 36, 29, 21, 13, 8, 2], [1, 5, 10, 17, 25, 32, 38, 38, 32, 25, 17, 10, 5, 1], [1, 4, 7, 13, 21,
    29, 35, 36, 35, 29, 21, 13, 7, 4, 1], [1, 2, 5, 10, 17, 25, 32, 36, 36, 32, 25, 17, 10, 5, 2, 1], [1, 2, 4, 7,
    13, 21, 28, 34, 36, 34, 28, 21, 13, 7, 4, 2, 1]]
SIGN = [[[2, 254], [207, 49], [189, 67], [179, 77], [174, 82], [163, 93], [157, 99]], [[58, 198], [245, 11], [238, 18],
    [232, 24], [225, 31], [220, 36], [211, 45]], [[1, 255], [210, 46], [190, 66], [178, 78], [169, 87], [162, 94],
    [152, 104]], [[48, 208], [242, 14], [235, 21], [224, 32], [214, 42], [205, 51], [190, 66]], [[1, 255], [162,
    94], [152, 104], [147, 109], [144, 112], [141, 115], [138, 118]], [[8, 248], [203, 53], [187, 69], [176, 80],
    [168, 88], [161, 95], [154, 102]]]
LSF2_PICK = ["aaaaaaaaaa", "bdbccbcbbb", "cbbbbbbbbb", "bccccbcbbb", "cddddccccc", "afddccccbb", "accccccccb", "cdgeeefeff",
    "ceffefegee", "ceehefeffe", "edddcdcccc", "bffgefefff", "chegffffff", "chfffffgfe", "ddfeefefee",
    "cddffeeeee", "ceegefefff", "cfegfffefe", "chefefefff", "cfeghgfgfe", "dghegffgef", "chgeeefeff",
    "effeggfgfe", "cffgfgegee", "efffdheffe", "cdeffgeffe", "cdcddecddd", "bbcccccdcc", "effgggfgef",
    "dffeeeeddc", "cfdhffeefe", "eefefgfgfe"]
WEIGHT_PICK = ["ABAAAAAAA", "BAAAAAAAA", "AAAAAAAAA", "BBBAAAABA", "ABAAAAAAA", "ABAAAAAAA", "BABBAAABA", "ABBAABBAA",
    "AABBABABB", "AABBAABBB", "AAAAAAAAA", "ABABBBBBA", "ABABBBBBA", "ABBBBBBBA", "BABBABBBB", "ABBBBBABA",
    "AABBABABA", "AABBBABBB", "ABBAABBBA", "AAABBBABA", "ABBAABABA", "ABBAAABBA", "AAAAABBBB", "AABBAAABB",
    "AAABABBBB", "ABBBBBBBA", "AAAAAAAAA", "AAAAAAAAA", "AABABBABA", "BAABAAAAA", "AAABBABAB", "BABBABBBB"]
MOUTHS = [[12, 35, 60, 83, 108, 132, 157, 180, 206, 228], [15, 32, 55, 77, 101, 125, 151, 175, 201, 225], [19, 42, 66, 89,
    114, 137, 162, 184, 209, 230], [12, 25, 50, 72, 97, 120, 147, 172, 200, 223], [26, 44, 69, 90, 114, 135, 159,
    180, 205, 225], [13, 22, 53, 80, 106, 130, 156, 180, 205, 228], [15, 25, 44, 64, 90, 115, 142, 168, 196, 222],
    [19, 24, 62, 82, 100, 120, 145, 168, 190, 214], [22, 31, 50, 79, 103, 120, 151, 170, 203, 227], [21, 29, 45,
    65, 106, 124, 150, 171, 196, 224], [30, 49, 75, 97, 121, 142, 165, 186, 209, 229], [19, 25, 52, 70, 93, 116,
    143, 166, 192, 219], [26, 34, 62, 75, 97, 118, 145, 167, 194, 217], [25, 33, 56, 70, 91, 113, 143, 165, 196,
    223], [21, 34, 51, 72, 97, 117, 145, 171, 196, 222], [20, 29, 50, 67, 90, 117, 144, 168, 197, 221], [22, 31,
    48, 66, 95, 117, 146, 168, 196, 222], [24, 33, 51, 77, 116, 134, 158, 180, 200, 224], [21, 28, 70, 87, 106,
    124, 149, 170, 194, 217], [26, 33, 53, 64, 83, 117, 152, 173, 204, 225], [27, 34, 65, 95, 108, 129, 155, 174,
    210, 225], [20, 26, 72, 99, 113, 131, 154, 176, 200, 219], [34, 43, 61, 78, 93, 114, 155, 177, 205, 229], [23,
    29, 54, 97, 124, 138, 163, 179, 209, 229], [30, 38, 56, 89, 118, 129, 158, 178, 200, 231], [21, 29, 49, 63,
    85, 111, 142, 163, 193, 222], [27, 48, 77, 103, 133, 158, 179, 196, 215, 232], [29, 47, 74, 99, 124, 151, 176,
    198, 220, 237], [33, 42, 61, 76, 93, 121, 155, 174, 207, 225], [29, 53, 87, 112, 136, 154, 170, 188, 208,
    227], [24, 30, 52, 84, 131, 150, 166, 186, 203, 229], [37, 48, 64, 84, 104, 118, 156, 177, 201, 230]]
SPLITS = {16: SPLIT16, 8: SPLIT8, 4: SPLIT4, 2: SPLIT2}
WEIGHTS = {"A": [179, 138, 140, 148, 151, 149, 153, 151, 163], "B": [116, 67, 82, 59, 92, 72, 100, 89, 92]}


def bits(pdf, k): return -math.log2(pdf[k] / 256) if pdf[k] else 99


class Coder:
    """Opus's range coder. One big integer, so carries take care of themselves."""
    def __init__(self): self.low, self.range, self.size = 0, 1 << 31, 31

    def put(self, pdf, k):
        total, below = sum(pdf), sum(pdf[:k])
        r = self.range // total
        if below:
            self.low += self.range - r * (total - below)
            self.range = r * pdf[k]
        else:
            self.range -= r * (total - pdf[k])
        while self.range <= 1 << 23: self.low <<= 8; self.range <<= 8; self.size += 8

    def done(self):
        z = self.size                       # the roundest number in the interval; the decoder fills in missing zeros
        while (self.low + (1 << z) - 1) >> z << z >= min(self.low + self.range, 1 << self.size): z -= 1
        v = (self.low + (1 << z) - 1) >> z << z
        return (v << -self.size % 8).to_bytes((self.size + 7) // 8, "big").rstrip(b"\0") or b"\0"


def levinson(power):
    """Power spectrum -> the 10 weights that best imitate it, and how loud their input should be."""
    N = len(power) - 1
    r = [sum(p * COS[i * k % (2 * N)] * (1 if 0 < i < N else .5) for i, p in enumerate(power)) / N for k in range(11)]
    a, e = [], r[0]
    for i in range(10):
        k = (r[i + 1] - sum(a[j] * r[i - j] for j in range(i))) / e
        a = [a[j] - k * a[i - 1 - j] for j in range(i)] + [k]
        e *= 1 - k * k
    return a, math.sqrt(e)


COS = [math.cos(math.pi * i / 64) for i in range(128)]
WAVES = [[[f(math.pi * i / 512 * (5.5 - k)) for k in range(12)] for i in range(513)] for f in (math.cos, math.sin)]


def line_spectrum(a):
    """The weights as 10 rising numbers, 0 to 32768, which is how SILK stores a mouth."""
    A, out = [1, *(-x for x in a), 0], []
    for table, sign in zip(WAVES, (1, -1)):
        c = [x + sign * y for x, y in zip(A, A[::-1])]
        v = [sum(x * y for x, y in zip(c, row)) for row in table]
        v[0] = v[0] or v[1]
        out += [(i + v[i] / (v[i] - v[i + 1])) * 64 for i in range(512) if v[i] * v[i + 1] < 0]
    return sorted(out) if len(out) == 10 else [32768 * k / 11 for k in range(1, 11)]


def spacing(codebook):
    out, c = [], [0, *codebook, 256]
    for k in range(1, 11):
        x = (1024 // (c[k] - c[k - 1]) + 1024 // (c[k + 1] - c[k])) << 16
        i = x.bit_length()
        y = (32768 if i & 1 else 46214) >> ((32 - i) >> 1)
        out.append(y + ((213 * (x >> (i - 8) & 127) * y) >> 16))
    return out


SPACING = [spacing(c) for c in MOUTHS]
STEP = {i: ((i << 10) - (i > 0) * 102 + (i < 0) * 102) * 11796 >> 16 for i in range(-10, 11)}


def nearest_mouth(want, voiced, thrift):
    """-> (codebook entry, 10 tweaks): closest match, minus a little for every bit it costs."""
    e = [0, *want, 32768]
    care = [1 / max(60, e[k] - e[k - 1]) + 1 / max(60, e[k + 1] - e[k]) for k in range(1, 11)]
    best = (math.inf,)
    for m in range(32):
        loss, res, tweaks = thrift * bits(LSF1[voiced], m), 0, [0] * 10
        for k in range(9, -1, -1):
            pdf, carry = LSF2[LSF2_PICK[m][k]], res * WEIGHTS[WEIGHT_PICK[m][k]][k] >> 8 if k < 9 else 0
            guess = round(((want[k] - MOUTHS[m][k] * 128) * SPACING[m][k] / 16384 - carry) / 184)
            options = []
            for t in {0, *(max(-10, min(10, guess + d)) for d in (-1, 0, 1))}:
                got = MOUTHS[m][k] * 128 + int((carry + STEP[t] << 14) / SPACING[m][k])
                cost = bits(pdf, max(-4, min(4, t)) + 4) + (bits(LSF_MORE, abs(t) - 4) if abs(t) > 3 else 0)
                options.append(((care[k] * (got - want[k])) ** 2 + thrift * cost, t, carry + STEP[t]))
            j, tweaks[k], res = min(options)
            loss += j
        best = min(best, (loss, m, tweaks))
    return best[1:]


def loudness(i):
    x = (0x1D1C71 * i >> 16) + 2090
    whole, f = 1 << (x >> 7), x & 127
    return (whole + ((-174 * f * (128 - f) >> 16) + f) * (whole >> 7)) / 65536


LOUDNESS = [loudness(i) for i in range(64)]


def talk(tr, loud=.35, pulse=2, thrift=.02, whisper=False):
    """20 ms per frame, three frames per packet, 12 kHz. pulse = height of each buzz above the built-in noise."""
    rate, count = 12000, -(-len(tr) // 60) * 3
    tr = tr + [{**tr[-1], "av": 0, "bands": [], "asp": 0}] * (count * 20 - len(tr))
    if whisper:
        loud *= 4
        tr = [{**p, "av": 0, "asp": p["asp"] + p["av"] * .5} for p in tr]
    memo = {}

    def model(ms):
        if ms not in memo:
            p, power = tr[ms], []
            c, gain = mouth(p["F"], rate)
            for i in range(65):
                tone = abs(response(c, gain, i * rate / 128, rate))
                power.append((p["av"] * tone) ** 2 + (hiss(p, i * rate / 128, tone) * (.2 if p["asp"] else .142)) ** 2)
            memo[ms] = levinson([x + max(power) * 2e-5 + 1e-12 for x in power])
        return memo[ms]

    packets, level, lag, clock, was_voiced = [], None, 0, 0.0, False
    for first in range(0, count, 3):
        out, kinds = Coder(), []
        for f in range(first, first + 3):
            part = tr[f * 20:f * 20 + 20]
            av, noisy = sum(p["av"] for p in part) / 20, sum(bool(p["bands"] or p["asp"]) for p in part)
            kinds.append(2 if av > .12 and not (noisy > 10 and av < .2) else 1 if noisy > 2 or av > .03 else 0)
        for kind in kinds: out.put([1, 1], int(kind > 0))
        out.put([1, 1], 0)                                      # no spare copies for lost packets
        for f, kind in enumerate(kinds, first):                 # kind: 0 silence, 1 hiss, 2 voice
            start, at, voiced = f == first, f * 20, kind == 2
            period = rate / (sum(p["f0"] for p in tr[at:at + 20]) / 20)
            out.put(TYPE[kind > 0], kind * 2 + (kind == 1))
            for s in range(4):                                  # loudness, every 5 ms
                need = model(at + s * 5 + 2)[1] * 37800 * loud * (math.sqrt(period) / pulse * .7 if voiced else 256 / 60)
                want = min(range(64), key=lambda i: abs(math.log(LOUDNESS[i] / max(need, 1e-3)))) if kind else 0
                if start and not s:
                    out.put(GAIN_HIGH[kind], want >> 3); out.put([32] * 8, want & 7)
                    level = max(want, level - 16) if level is not None else want
                else:
                    land = [max(0, min(63, max(2 * d - 16, level + d - 4))) for d in range(41)]
                    d = min(range(41), key=lambda d: abs(land[d] - want) + .22 * bits(GAIN_STEP, d))
                    level = land[d]; out.put(GAIN_STEP, d)
            ms = at + 11 if voiced else max(range(at + 6, at + 15, 2), key=lambda m: model(m)[1])
            m, tweaks = nearest_mouth(line_spectrum(model(ms)[0]), int(voiced), thrift if kind else 9)
            out.put(LSF1[voiced], m)
            for pick, t in zip(LSF2_PICK[m], tweaks):
                out.put(LSF2[pick], max(-4, min(4, t)) + 4)
                if abs(t) > 3: out.put(LSF_MORE, abs(t) - 4)
            out.put(BLEND, 2 if voiced and was_voiced else 4)   # start halfway from the previous mouth
            pulses = [0] * 240
            if voiced:
                old, lag = lag, max(24, min(215, round(period)))
                step = lag - old + 9 if was_voiced and not start else None
                if step is not None: out.put(LAG_STEP, step if 1 <= step <= 20 else 0)
                if step is None or not 1 <= step <= 20: out.put(LAG_HIGH, (lag - 24) // 6); out.put(LAG_LOW, (lag - 24) % 6)
                out.put(CONTOUR, 0); out.put(PERIODICITY, 0)
                for s in range(4): out.put(LTP, 0)
                if start: out.put([128, 64, 64], 0)
                if not was_voiced: clock = f * 240 + 4
                while clock < (f + 1) * 240: pulses[int(clock) - f * 240] = pulse; clock += period
            was_voiced = voiced
            seed = (f + 1) % 4
            out.put([64] * 4, seed)
            for i in range(240):                                # the decoder flips signs at random, so flip them first
                seed = seed * 196314165 + 907633515 & 0xFFFFFFFF
                if seed >> 31: pulses[i] *= -1
                seed = seed + pulses[i] & 0xFFFFFFFF
            blocks = [pulses[i:i + 16] for i in range(0, 240, 16)]
            totals = [sum(map(abs, b)) for b in blocks]
            rates = RATE[voiced]
            r = min(range(9), key=lambda r: bits(rates, r) + sum(bits(COUNT[r], n) for n in totals))
            out.put(rates, r)
            for n in totals: out.put(COUNT[r], n)

            def place(b):
                n, half = sum(map(abs, b)), len(b) // 2
                if n and half: out.put(SPLITS[len(b)][n - 1], sum(map(abs, b[:half]))); place(b[:half]); place(b[half:])
            for b in blocks: place(b)
            for b, n in zip(blocks, totals):
                for v in b:
                    if v: out.put(SIGN[kind * 2 + (kind == 1)][min(n, 6)], int(v > 0))
        packets.append(b"\x38" + out.done())
    return ogg_opus(packets, toc_duration)


# ---------------------------------------------------------------- the pieces

HELLO = "| HH AH0 L OW1 W ER1 L D | DH EH1 R IH1 Z N OW1 B AA1 D IY0 IH0 N HH IH1 R |".split()
# "I am a codec. There is no recording of me."
CODEC = ("| AY1 AE1 M AH0 K OW1 D EH2 K | DH EH1 R IH1 Z N OW1 R IH0 K AO1 R D IH0 NG AH0 V M IY1 |").split()
DAISY = [("D EY1", 62, 3), ("Z IY1", 59, 3), ("D EY1", 55, 3), ("Z IY1", 50, 3), ("G IH1 V", 52, 1), ("M IY1", 54, 1),
         ("Y AO1 R", 55, 1), ("AE1 N", 52, 2), ("S ER1", 55, 1), ("D UW1", 50, 6),
         ("AY1 M", 57, 3), ("HH AE1 F", 62, 3), ("K R EY1", 59, 3), ("Z IY1", 55, 3), ("AO1 L", 52, 1), ("F AO1 R", 54, 1),
         ("DH AH1", 55, 1), ("L AH1 V", 57, 2), ("AH1 V", 59, 1), ("Y UW1", 57, 6)]


def daisy():
    """Daisy Bell (1892), which an IBM 704 famously sang in 1961."""
    return track(" ".join(["|"] + [s for s, _, _ in DAISY] + ["|"]).split(),
                 melody=[(440 * 2 ** ((m - 69) / 12), beats * .3) for _, m, beats in DAISY])


def hello(): return pulses(track(HELLO))
def codec(): return talk(track(CODEC))
def secret(): return talk(track(CODEC), whisper=True)
def bicycle(): return loops(daisy())
def daisybell(): return talk(daisy())


def phonemes(text, book=pathlib.Path(__file__).parent / "__pycache__" / "cmudict.txt"):
    if not book.exists():
        book.parent.mkdir(exist_ok=True)
        book.write_bytes(urllib.request.urlopen("https://raw.githubusercontent.com/cmusphinx/cmudict/master/cmudict.dict").read())
    words = {}
    for line in book.read_text().splitlines():
        word, *sounds = line.split("#")[0].split()
        words.setdefault(word, sounds)
    words.update({"the": ["DH", "AH0"], "a": ["AH0"], "of": ["AH0", "V"], "to": ["T", "AH0"]})
    out = ["|"]
    for w in re.findall(r"[a-z']+|[,.;:!?]", text.lower()):
        if w[0] in ",.;:!?": out.append("|")
        elif w in words: out += words[w]
        else: sys.exit(f"CMUdict doesn't know '{w}'. Spell it another way?")
    return out if out[-1] == "|" else out + ["|"]


if __name__ == "__main__":
    if len(sys.argv) > 1:
        tr = track(phonemes(" ".join(sys.argv[1:])))
        for name, data in ("speech.flac", pulses(tr)), ("speech.opus", talk(tr)):
            pathlib.Path(name).write_bytes(data)
            print(f"{name}  {len(data)} bytes  {len(tr) / 1000:.1f} s")
    else:
        codecmusic.main({"flac": [hello, bicycle], "opus": [codec, secret, daisybell]})
