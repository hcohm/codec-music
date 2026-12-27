#!/usr/bin/env python3
"""Codec music: audio files with (almost) no audio data in them. Stdlib only.

FLAC   sample = warm-up, then x[n] = (sum(c[i] * x[n-1-i]) >> shift) + residual.
       The residual is always 0 and costs 9 bits per frame, so the predictor IS the synth.
Opus   Nearly any bytes decode. Feed it things that are not audio.

    python3 codecmusic.py      writes gallery/*, verifies with flac + ffmpeg
"""
import math, pathlib, random, struct, subprocess, sys

OUT = pathlib.Path(__file__).parent / "gallery"


# ---------------------------------------------------------------- FLAC writer

def crc(data, poly, bits):
    c, top, mask = 0, 1 << (bits - 1), (1 << bits) - 1
    for b in data:
        c ^= b << (bits - 8)
        for _ in range(8):
            c = ((c << 1) ^ poly if c & top else c << 1) & mask
    return c


def pack(fields):
    """[(value, width), ...] -> bytes, big-endian, zero-padded to a byte."""
    s = "".join(format(v & ((1 << w) - 1), f"0{w}b") for v, w in fields)
    s += "0" * (-len(s) % 8)
    return int(s, 2).to_bytes(len(s) // 8, "big")


SILENCE = [(0b1111, 4), (0, 5)]     # escaped partition, 0 bits per residual sample


def lpc(warmup, coefs, shift):
    """One channel of one frame. coefs[0] applies to the most recent sample."""
    assert len(warmup) == len(coefs) <= 32 and 0 <= shift <= 15
    prec = max(max(c, ~c).bit_length() + 1 for c in coefs)
    assert prec <= 15, f"coefficient needs {prec} bits"
    return lambda bps: ([(0b01_00000 | len(coefs) - 1, 7), (0, 1)] + [(x, bps) for x in warmup]
                        + [(prec - 1, 4), (shift, 5)] + [(c, prec) for c in coefs]
                        + [(0, 6)] + SILENCE)


def fixed(warmup):
    """Built-in polynomial predictor (order = len(warmup) <= 4): no coefficients at all."""
    return lambda bps: ([(0b001000 | len(warmup), 7), (0, 1)] + [(x, bps) for x in warmup]
                        + [(0, 6)] + SILENCE)


def flac(rate, bps, blocksize, frames, midside=False):
    """frames: list of per-frame channel lists. All frames share one blocksize."""
    ch = len(frames[0])
    assert 16 <= blocksize <= 65535 and len(frames) < 128     # ponytail: 1-byte frame numbers
    info = pack([(blocksize, 16), (blocksize, 16), (0, 24), (0, 24), (rate, 20), (ch - 1, 3),
                 (bps - 1, 5), (blocksize * len(frames), 36), (0, 128)])
    out = b"fLaC\x80\0\0\x22" + info
    power = blocksize.bit_length() - 1
    short = 8 <= power and blocksize == 1 << power
    for i, subs in enumerate(frames):
        head = pack([(0xFFF8, 16), (power if short else 7, 4), (0, 4),
                     (0b1010 if midside else ch - 1, 4), (0, 4), (i, 8)]
                    + ([] if short else [(blocksize - 1, 16)]))
        head += bytes([crc(head, 0x07, 8)])
        body = head + pack(sum((s(bps + (midside and c == 1)) for c, s in enumerate(subs)), []))
        out += body + crc(body, 0x8005, 16).to_bytes(2, "big")
    return out


def modes(partials, rate, shift, gain):
    """[(hz, amplitude, seconds to 1/e; negative grows)] -> (warmup, coefs, shift)"""
    poly = [1.0]
    for hz, _, tau in partials:
        r, w = math.exp(-1 / (tau * rate)), 2 * math.pi * hz / rate
        quad = [1, -2 * r * math.cos(w), r * r]
        poly = [sum(poly[j] * quad[i - j] for j in range(len(poly)) if 0 <= i - j < 3)
                for i in range(len(poly) + 2)]
    warm = [round(gain * sum(a * math.exp(-n / (t * rate)) * math.sin(2 * math.pi * hz * n / rate)
                             for hz, a, t in partials)) for n in range(len(poly) - 1)]
    return warm, [round(-c * (1 << shift)) for c in poly[1:]], shift


# ---------------------------------------------------------------- Opus writer

def ogg_opus(packets, frame48, channels=1, gain_db=0):
    """packets: raw Opus packets (<255 bytes). frame48(packet) -> duration in 48 kHz samples."""
    head = b"OpusHead" + struct.pack("<BBHIhB", 1, channels, 0, 48000, gain_db * 256, 0)
    pages = [([head], 0), ([b"OpusTags" + struct.pack("<II", 0, 0)], 0)]
    pos = 0
    for i in range(0, len(packets), 255):
        chunk = packets[i:i + 255]
        pos += sum(map(frame48, chunk))
        pages.append((chunk, pos))
    out = b""
    for seq, (chunk, gran) in enumerate(pages):
        flags = 2 * (seq == 0) + 4 * (seq == len(pages) - 1)
        assert all(len(p) < 255 for p in chunk)
        page = (b"OggS" + struct.pack("<BBqIII", 0, flags, gran, 1, seq, 0)
                + bytes([len(chunk)]) + bytes(map(len, chunk)) + b"".join(chunk))
        out += page[:22] + crc(page, 0x04C11DB7, 32).to_bytes(4, "little") + page[26:]
    return out


def toc_duration(packet):
    """48 kHz samples in a single-frame packet, from its first byte (RFC 6716 s3.1)."""
    cfg = packet[0] >> 3
    if cfg < 12: return (480, 960, 1920, 2880)[cfg % 4]
    if cfg < 16: return (480, 960)[cfg % 2]
    return (120, 240, 480, 960)[cfg % 4]


# ---------------------------------------------------------------- the pieces

def sine():
    """Two warm-up samples and two coefficients."""
    return flac(8000, 16, 65535, [[lpc(*modes([(220, 1, 1e9)], 8000, 13, 16000))]])


def bell():
    """Mid and side are separate resonators; the stereo transform mixes them."""
    mid = modes([(523, .5, 1.6), (1407, .3, .9), (2890, .2, .5)], 8000, 11, 14000)
    side = modes([(526, .6, 2.0), (2093, .3, .7)], 8000, 12, 14000)
    return flac(8000, 16, 65535, [[lpc(*mid), lpc(*side)]], midside=True)


def swell():
    """Feedback a hair above 1: a whisper of +-5 LSB, plus rounding error, grows for 8 s."""
    rnd = random.Random(2)
    def drone(period, gain):            # negative feedback: pitch is rate / (2 * period), no DC drift
        return lpc([rnd.randint(-5, 5) for _ in range(period)], [0] * (period - 1) + [-gain], 11)
    return flac(8000, 16, 65535, [[drone(32, 2054), drone(24, 2052)]], midside=True)


def loom():
    """Karplus-Strong in the LPC: 32 taps, nearly all zero. One frame = one note."""
    rnd = random.Random(7)
    noise = [rnd.randrange(-1300, 1300) for _ in range(32)]
    def pluck(p):
        c = [0] * (p + 1)
        c[p - 2], c[p - 1], c[p] = -1, -2, -1     # negative feedback: pitch is rate / 2p, no DC drift
        return lpc(noise[:p + 1], c, 2)
    kick = lpc(*modes([(62, 1, .05)], 8000, 12, 1300))
    hat = lpc(*modes([(3300, 1, .008)], 8000, 12, 500))
    tune = [30, 20, 15, 24, 12, 15, 20, 24] * 2 + [27, 18, 15, 24, 12, 18, 10, 9] * 2
    drums = [kick, hat, hat, kick, hat, kick, hat, hat]
    return flac(8000, 12, 1536, [[pluck(p), drums[i % 8]] for i, p in enumerate(tune * 2)],
                midside=True)


def overflow():
    """ILLEGAL. x = n(n+1)/2 and its cubic cousin, wrapping mod 2^16. No coefficients."""
    return flac(16000, 16, 65535, [[fixed([0, 1, 3]), fixed([0, 1, 4, 10])]])


JABBERWOCKY = """'Twas brillig, and the slithy toves
Did gyre and gimble in the wabe:
All mimsy were the borogoves,
And the mome raths outgrabe.

"Beware the Jabberwock, my son!
The jaws that bite, the claws that catch!
Beware the Jubjub bird, and shun
The frumious Bandersnatch!"

He took his vorpal sword in hand;
Long time the manxome foe he sought--
So rested he by the Tumtum tree
And stood awhile in thought.

And, as in uffish thought he stood,
The Jabberwock, with eyes of flame,
Came whiffling through the tulgey wood,
And burbled as it came!

One, two! One, two! And through and through
The vorpal blade went snicker-snack!
He left it dead, and with its head
He went galumphing back.
"""


def jabberwocky():
    """The payload is the poem. A packet starts at each letter that is a legal header byte."""
    text = (" " + JABBERWOCKY).encode()
    cuts = [0]
    for i, b in enumerate(text):
        if i and b & 3 == 0:                # low bits 00 = one frame
            cuts.append(i)
    packets = [text[a:b] for a, b in zip(cuts, cuts[1:] + [len(text)])]
    assert b"".join(packets) == text
    return ogg_opus(packets, toc_duration, 2, gain_db=-6)


def ghost():
    """SILK, the speech half of Opus. The first bytes of a packet pick loudness, vocal-tract
    filter and pitch, so hold those (a "vowel") and randomize the rest (the "breath")."""
    vowels = ["a7f0cbcd1ee17381d2", "4549f0cb6b7ade746e", "83137ec553f037f673", "3a8652fed0cd0ad2f1",
              "6aadff8e714f2ffd8e", "5b53c405cb8eeeb92c", "a3da9394fef890e240", "41ecbc4ed7d7a7a169"]
    rnd = random.Random(3)
    return ogg_opus([b"\x58" + bytes.fromhex(v) + rnd.randbytes(12)
                     for v in vowels * 3 for _ in range(rnd.choice([3, 5, 7]))], toc_duration, gain_db=-9)


def phantom():
    """Each note is one 40 ms burst, then six 1-byte packets that say "packet lost".
    The ringing tail is libopus's loss concealment guessing; other decoders play silence."""
    hits = [bytes.fromhex(h) for h in (
        "f8b20c3a0963ce884032a9", "f84ed2e58c1492f4d05c20",
        "f8ef0933cf27737e036e0e51ea8722fbb9", "f834838f714442b74260ca2a04b615acc1",
        "f8b20c3a0963ce884032a9", "f8a902d953e8060e134f7b",
        "f8657d2959b799d23516d905bbbb7cf0dc", "f8222348f0769d7d6c8e28cf3b07ebafd7")]
    return ogg_opus([p for h in hits * 5 for p in [h, h] + [b"\xf8"] * 6], toc_duration, gain_db=-12)


PIECES = {"flac": [sine, bell, swell, loom, overflow], "opus": [jabberwocky, ghost, phantom]}


# ---------------------------------------------------------------- render + check

def run(*cmd):
    return subprocess.run(cmd, capture_output=True)


def main(gallery=PIECES):
    OUT.mkdir(exist_ok=True)
    failed = False
    for ext, pieces in gallery.items():
        for piece in pieces:
            f = OUT / f"{piece.__name__}.{ext}"
            f.write_bytes(piece())
            src = ["-c:a", "libopus"] * (ext == "opus") + ["-i", f]    # reference decoder
            dec = run("ffmpeg", "-v", "error", *src, "-f", "s16le", "-ar", "48000", "-ac", "2", "-")
            secs = len(dec.stdout) / 192000
            legal = run("flac", "-ts", f).returncode == 0 if ext == "flac" else not dec.stderr
            expected = piece is not overflow
            failed |= legal != expected or not any(dec.stdout)
            print(f"{f.name:18}{f.stat().st_size:6} bytes {secs:6.2f} s  "
                  f"{len(dec.stdout) // f.stat().st_size:6}x  {'valid' if legal else 'INVALID'}"
                  f"{'' if legal == expected else '   <-- UNEXPECTED ' + dec.stderr.decode()[:300]}")
            run("ffmpeg", "-y", "-v", "error", *src, "-lavfi",
                "showspectrumpic=s=900x300:legend=0:drange=90", OUT / f"{piece.__name__}.png")
    sys.exit(failed)


if __name__ == "__main__":
    main()
