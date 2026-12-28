# Codec music
**This 64-byte file is 8.2 seconds of sound. There is no recording inside it.**

```
66 4c 61 43 80 00 00 22 ff ff ff ff 00 00 00 00 00 00 01 f4 00 f0 00 00 ff ff 00 00 00 00 00 00
00 00 00 00 00 00 00 00 00 00 ff f8 70 00 00 ff fe 89 42 00 00 0a bf e6 bf 0c c0 00 07 80 4f 22
```

It's a real FLAC file, and ordinary FLAC players can play it. The *decoder* makes the sound.

### ▶ [Play with it in your browser](https://hcohm.github.io/codec-music/)

[![The playground: draggable tones on a spectrogram, with sliders for each voice](assets/playground.png)](https://hcohm.github.io/codec-music/)

## WTF is this?

[JPEG XL art](https://jpegxl.info/art/) is generative art made with an image format. Instead of compressing a picture,
the artist writes the prediction rules that the format uses for compression, and the decoder draws the picture from
those rules alone. The files are often smaller than this paragraph.

This is the same idea for sound.

## What's going on?

FLAC shrinks audio by guessing. For each sample, the decoder:

1. looks at up to 32 samples it has already produced,
2. multiplies each by a small number from the file and adds them up, which is the **guess**,
3. adds a stored **correction**, because the guess is normally a bit wrong.

In a normal song, nearly the whole file is corrections. But the format lets you say "all the corrections are zero" in
9 bits, for up to 65,535 samples at once. Do that and nothing holds the guess to reality anymore. The decoder just keeps
guessing from its own guesses, and with the right numbers, that feedback loop *is* an instrument.

Here is everything in those 64 bytes:

| Bytes | What they are |
|---|---|
| 42 | File header: 8,000 Hz, 16 bits, mono, 65,535 samples |
| 8 | Frame header |
| 12 | The sound: two starting samples, two multipliers, and "all corrections are zero" |
| 2 | Checksum |

The two starting samples are `0` and `2751`. The rest is this, 65,533 times:

```
x[n] = (16140 * x[n-1] - 8192 * x[n-2]) >> 13
```

That is a 220 Hz sine wave. As plain 16-bit audio it would take 131,070 bytes.

Different numbers give different instruments:

- **Multipliers that fade a little** make bells and chords.
- **One echo from up to 32 samples ago, blurred slightly**, makes a plucked string.
- **Feedback a hair above 1** makes near-silence, plus rounding errors, grow into a drone.
- **A new frame** resets everything, so one frame is one note, and many frames are a melody.

### The Opus version is dumber

Opus is a lossy format that will decode almost any bytes you give it. A space, and letters such as `h`, `l`, `p` and `t`,
happen to be valid packet headers. So you can use *Jabberwocky* as the audio data, as plain readable text, and it plays.
It comes out as short bursts of garbled noise.

### It talks

A voice is a buzz ringing through a mouth, and the mouth is a filter that predicts each sample from the last few. That is
exactly what these formats store. So the page turns your words into mouth shapes and writes those into the file:

- **FLAC:** one frame for every buzz of the vocal cords. The starting samples are the buzz, the multipliers are the mouth,
  and the corrections are still all zero.
- **Opus** has a speech codec inside, SILK. The page writes its settings by hand: mouth, loudness, pitch, and one pulse per
  buzz. That takes about 700 bytes per second. Leave out the pulses and it whispers, because the decoder adds its own hiss.

It sounds like a robot. A speech recognizer gets roughly 7 words in 10 right on sentences it can't
guess, and slower speech is easier to understand.

![Words as blocks on a spectrogram of the voice](assets/talk.png)

## Hear some

Open one and press Play. The whole patch is stored in the link.

| | File size | Length | |
|---|---|---|---|
| [**Hello**](https://hcohm.github.io/codec-music/#p-880emci1podtkehwa0inaydm5lfsavqx9pszihd7ru9lkmp5emwhnrsj7ddd0563wfgf6hnsc8t2vy65wcd6kd82dddodgqp4s6wt) | 2,624 bytes | 4.2 s | A voice, saying it isn't a recording |
| [**Daisy**](https://hcohm.github.io/codec-music/#p-3gs5vlonemaoy48hfufdhyacua71skv7be4j1a3tw6c5aotj68or470g7d595r1ikcnt5q0fb43ol4taurj5fi9wxtns7inify2jgm3rl00zillassnvine8i9367zejw9phtrogyxr2qbcp76yiwthztg0uv041quz0b9bk2ix0c2lpultotz1p50sgbhxy23y22898515foev6l86iyg6szqgfhb) | 11,437 bytes | 14.6 s | *Daisy Bell*, sung, as a computer first did in 1961 |
| [**Sine**](https://hcohm.github.io/codec-music/#p-ez15okreff53fimdsir58uzboie8dap9fh0knah24pwyjoqcrh37p8lv8736mivgu22ljsi6wcwrwikvboj2wlicxnjnh0zcrqep9ce8) | 64 bytes | 8.2 s | As small as it gets |
| [**Bell**](https://hcohm.github.io/codec-music/#p-7ful5juxfxmt87vxgnacb01chh7222vqqij3fbok23kbj08wrtxl4tqymb06o4l25ppl1sglrpyqitu6nvgdoxvyh8unmlkcyck7wb35xe46bwkoy5jxum76wuu95zpertkmr6o34gyzq4b9u9v57conwf2p9n8x3v5p5q5euw1wedsx1872) | 100 bytes | 8.2 s | Five decaying tones |
| [**Chord**](https://hcohm.github.io/codec-music/#p-2jp9qgjka0nh639vo7jkqm6wbe2lmvpoa6u1txrhuc8sge2vrefugqln829lj00g0qwpmbel28h23x6m06st79ic43rr9ulbsytt1sk0sokxiqsdszihgrad3asui8vr9ytv9hxnfu8971byxxkmsgh90c6ur82x7r86cp0hqhi) | 248 bytes | 8.2 s | Seven tones, two feedback loops |
| [**Swell**](https://hcohm.github.io/codec-music/#p-rbogdc90rsbrwmim6dhnb3j1uzphkgmu8l9k1yif5pw6p5debz3frld8sd9ovzxxauby9syqkec64up4bwyy2ro39wroo99qcojkxpfpj6buc0po7jxqohgl5zffwtstjvurg0facbfqcc2m2uupyy761zjlz5) | 266 bytes | 8.2 s | Rounding error growing into a chord |
| [**Reeds**](https://hcohm.github.io/codec-music/#p-ab5r5ritdfc3jyn4llzxtuv6enfrrjjnc4rbwdmmz558qgbw3ot8feas5hztv3glbf9s3z3pemby0sqxwubz8oh04vik6ikitcn7qh771sa6owltb5uq7v8xehtz8b7h7psclqqr4t4tqep04uqdf) | 210 bytes | 8.2 s | Three echoes per voice, all at odd distances |
| [**Loom**](https://hcohm.github.io/codec-music/#p-2qbbri910xqvoldetvhkdsa86ll2d0z38te6ta2o123qyfp0d254j1zsbk57tc3e1smzzgcd1hh11s7c4czbc1oxk4uw8ku9fxcy9vuqwdvsa9cb2kyou1a3dlswfxvye5do6s1xw6kfriaquitph10m2vm2g3yat1ft4jo5nppd1wm2ar5kfa3qew64pm7n5x9fyh0s44rk9w7xslu0wei2ze258op582t0t0poyg3v) | 2,976 bytes | 6.1 s | Strings and drums |
| [**Gamelan**](https://hcohm.github.io/codec-music/#p-37kt7po62hhzefwetzlto62zee32iiov5a2adwj5mqic5axt3spqgopqfsrvy5ggrdx3g8elp6vze02hg3nieowknqgol4hzih70i71656mm9xd8190463jk8maqzyor7kz80f98j1u9j6zxehvt6w66ncwgahqatmull286ypgcz34hzwr2mpjr745mmaq4pymge44k9g7a5v5cs5cs86ioie261b) | 1,254 bytes | 8.4 s | Metal bars that keep missing each other |
| [**Overflow**](https://hcohm.github.io/codec-music/#p-4hjzw998hg1x77n0mmffgwpqf98gwwn9ypc09joke64yk18f9yumx25uperyo12jo4kmr3ghlml5wbvlqrvk3sbqmum3xde8g8g8iwa48m2ciaahqqstejk58z5zwg) | 72 bytes | 4.1 s | ⚠️ Harsh. Breaks the spec on purpose |
| [**Jabberwocky**](https://hcohm.github.io/codec-music/#p-1ho4pdv7hcumybyywf60d6jxjuiv61vriwxfaisz7n64ze1es0trh9cflz9r78522ctwxo8zsvcqydgz04mvpsv94qz6ngtgxeuj2leh6ynlzo4u21wu7htkbjjxqsijktkaluuq475qkv4ee5bqhwwpndwhg1mq2s4zag0o5co1bcqntf4dpho0qg5umx3u0wjrjlbg6ek612gyglm8qiorzzrj043fafex2lf1nuisknbyh71mhwpiycu77pt7m5jr0kovv9lm0fkot8p34sl0jiyql6if6qet0zka9ynfthk8rlmxa8w5gf88xfqqryfe8mtaiavk0da2cww4m0j5ad0q9r0rcy4alog1dnpur61jjla6qithkc1fp59ikymllqktkluy4wg03e3g72bbehh864zcfb3ysrbiawbhuvv7pe4lfb8uzi4lsms5f5y6fdz2vn8nlhg9z4npwcomyl8ij4fzi6nszggh032kvs2pfdsu3vz21tvz1rdgpcfhcjjq1mhisnmxg2cj2cut2iokl4yc812yjq0tuzydt2kpqi64y0w250vcpdtjrcq0vualdtjs8zy7cxjdakwrm04glr) | 1,084 bytes | 3.6 s | The poem, as Opus audio data |

![The melody grid and spectrogram of a looping string and drum pattern](assets/melody.png)

## Make your own

In the [playground](https://hcohm.github.io/codec-music/) you can:

- edit right on the spectrogram: click an empty spot to add a tone, note or drum, drag to move it, press Delete to remove it
- make it talk: type anything in English, drag each word up for pitch or right to stretch it, fix its sounds, shape words and notes with an ADSR envelope, or press **Sing it**
- pick instruments and move sliders
- paint melodies and drums on a grid
- click any word of *Jabberwocky* to hear it, respell it, repeat it, move it or stretch it, or type your own text
- press **Surprise me** or **Mutate** until something good falls out
- write the patch as text; the reference is at the bottom of the page
- see what every byte in the file is for
- download the file, or share the patch as a link

It's one HTML file with no dependencies and no server. Your browser's own FLAC decoder plays the result.

## Things that get in the way

- **15-bit multipliers.** A chord needs very exact numbers, and rounding wrecks them: a plain C major chord came out more
  than an octave off. The page searches for a longer set of multipliers that survives rounding, which gets it within about
  0.3 cents. Low, tightly packed chords still don't fit, so they get merged or ring shorter.
- **Always rounding down.** That `>>` pulls the sound slightly downward on every sample, and it adds up.
- **Two voices.** Each stereo channel is one feedback loop. FLAC's stereo compression is what mixes them into both ears.
- **Overflow is illegal.** That preset breaks the spec on purpose by letting numbers wrap around. Browsers based on
  ffmpeg play it, while the official `flac` tool refuses.

## What's in here

| | |
|---|---|
| [`index.html`](index.html) | The playground, including its FLAC and Opus writers |
| [`test_playground.mjs`](test_playground.mjs) | Checks the playground against the real `flac` decoder, sample for sample |
| [`codecmusic.py`](codecmusic.py) | The original experiment: a standalone Python script that writes most of `gallery/` |
| [`speech.py`](speech.py) | The talking experiment. `python3 speech.py "any text"` writes a FLAC and an Opus file |
| [`gallery/`](gallery) | Output of both scripts, with spectrograms |

A few pieces exist only in the gallery. [`secret.opus`](gallery/secret.opus) is a whisper, and
[`bicycle.flac`](gallery/bicycle.flac) sings *Daisy Bell* in FLAC. [`ghost.opus`](gallery/ghost.opus) feeds random bytes to Opus's speech model.
[`phantom.opus`](gallery/phantom.opus) plays short bursts and then claims that packets were lost, so the decoder makes up
the rest. Different decoders make up different things.

```sh
python3 codecmusic.py        # rebuild the gallery; needs flac, and ffmpeg with libopus
python3 speech.py            # rebuild the talking part of it
node test_playground.mjs     # needs flac
```

The format details come from [RFC 9639](https://www.rfc-editor.org/rfc/rfc9639.html) (FLAC; the 9-bit trick is section
9.2.7.1) and [RFC 6716](https://www.rfc-editor.org/rfc/rfc6716.html) (Opus). The pronunciation rules were learned from
[CMUdict](https://github.com/cmusphinx/cmudict) ([license](assets/CMUDICT-LICENSE.txt)).
