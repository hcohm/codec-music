// node test_playground.mjs   (needs flac and the files codecmusic.py writes to gallery/)
import assert from 'node:assert';
import {readFileSync} from 'node:fs';
import {spawnSync} from 'node:child_process';

const core = readFileSync(new URL('index.html', import.meta.url), 'utf8').match(/<script id="core">([\s\S]*?)<\/script>/)[1];
const names = 'sounds, parseTalk, writeTalk, compile, mutate, random, surprise, tame, parse, write, spread, gather, fit, midiHz, noteMidi, noteName, PRESETS';
const {sounds, parseTalk, writeTalk, compile, mutate, random, surprise, tame, parse, write, spread, gather, fit, midiHz, noteMidi, noteName, PRESETS} = new Function(`${core}; return {${names}}`)();

// Same bytes as the independent Python writer
const golden = {
  'sine.flac': 'tones 220:16000 >> 13',
  'bell.flac': 'stereo mix\ntones 523:7000:1.6 1407:4200:.9 2890:2800:.5 >> 11\ntones 526:8400:2 2093:4200:.7 >> 12',
  'overflow.flac': PRESETS.Overflow, 'jabberwocky.opus': PRESETS.Jabberwocky,
};
for (const [file, text] of Object.entries(golden)) assert.deepEqual(Buffer.from(compile(text).bytes), readFileSync(new URL(`gallery/${file}`, import.meta.url)), file);
assert.equal(compile(PRESETS.Sine).bytes.length, 64);

// Our simulation equals the reference decoder, sample for sample; `wild` says exactly when flac refuses
function check(name, text) {
  const art = compile(text), r = spawnSync('flac', ['-dcs', '-'], {input: art.bytes, maxBuffer: 1e8});
  assert.equal(r.status === 0, !art.wild, `${name}: flac exit ${r.status}, wild ${JSON.stringify(art.wild)}`);
  if (art.wild) return;
  const wav = r.stdout, bits = wav.readUInt16LE(34), size = Math.ceil(bits / 8), at = wav.indexOf('data') + 8;
  const ours = art.pcm, ch = ours.length, pad = (8 - ((art.talk ? 10 : Number(text.match(/bits (\d+)/)?.[1] ?? 16)) % 8)) % 8;
  for (let n = 0; n < ours[0].length; n++) for (let c = 0; c < ch; c++) {
    const got = size === 1 ? wav[at + n * ch + c] - 128 : wav.readIntLE(at + (n * ch + c) * size, size);
    if (got !== ours[c][n] << pad) assert.fail(`${name}: sample ${n} channel ${c} is ${got}, expected ${ours[c][n] << pad}`);
  }
}
for (const [name, text] of Object.entries(PRESETS)) if (!/^(talk|opus)/.test(text)) { check(name, text); assert.equal(!!compile(text).wild, name === 'Overflow', name); }
check('8-bit', 'bits 8\nsamples 9000\npluck 20 noise 90 1');
check('24-bit', 'bits 24\nsamples 4096\nstereo mix\ntones 300:4000000:1 >> 13\ntones 500:3000000:-9 >> 13');

const rnd = random(1);
for (const name of ['Bell', 'Loom', 'Reeds']) for (let i = 0, t = PRESETS[name]; i < 6; i++) { const m = mutate(t, rnd); assert.notEqual(m, t); check(`${name} mutation ${i}`, t = m); }

for (const [text, error] of [['', /Add a voice/], ['tones 220:999999 >> 13', /doesn't fit/], ['tones 220:1 >> 15', /too big/], ['pluck 40 noise 1', /2 to 31/],
  ['\nwobble 3', /Line 2/], ['drone 5 -1 >> 1', /needs noise/], ['constructor 1', /Line 1/], ['pluck {} noise 9', /needs a number/], ['pluck C2 noise 9', /lowest is C3/], ['drum gong 9', /one of kick/]]) assert.throws(() => compile(text), error, text);

// Structure round trips, and edits land in the text without disturbing the rest
for (const [name, text] of Object.entries(PRESETS)) if (!/^(talk|opus)/.test(text)) assert.equal(write(parse(text)), text, name);
const p = parse('# hi\ntones C#4:900:1 # keep me\n');
Object.assign(p.o, {frames: 4, samples: 2000}); p.voices[0].play = [gather(['C4', '~', 'C4', '~'])];
assert.equal(write(p), '# hi\nsamples 2000\nframes 4\ntones C#4:900:1 play {C4 ~} # keep me\n');
assert.deepEqual(spread('{a b}:{1 2 3}'), ['a:1', 'b:2', 'a:3', 'b:1', 'a:2', 'b:3']);
assert.equal(noteName(noteMidi('F#3')), 'F#3');

// Pitches come out right: count upward zero crossings of the decoded sound
const heard = text => { const {pcm: [x], rate} = compile(text); let n = 0, a = 0, b = 0; for (let i = 1; i < x.length; i++) if (x[i - 1] < 0 && x[i] >= 0) { n++; a ||= i; b = i; } return (n - 1) * rate / (b - a); };
const period = (text, near) => {                 // autocorrelation peak, for sounds rich in overtones
  const x = compile(text).pcm[0].subarray(500, 4500), at = l => { let s = 0; for (let i = 0; i + l < x.length; i++) s += x[i] * x[i + l]; return s / (x.length - l); };
  const l = Array.from({length: Math.ceil(near * .3) + 3}, (_, i) => Math.floor(near * .85) + i).reduce((b, l) => at(l) > at(b) ? l : b), [u, v, w] = [at(l - 1), at(l), at(l + 1)];
  return l + (u - w) / (2 * (u - 2 * v + w));
};
for (const note of ['C3', 'F#3', 'A4', 'C5']) for (const extra of ['', ' .5', ' .9 .995', ' 1 1']) {
  const want = 8000 / midiHz(noteMidi(note)), got = period(`samples 8000\npluck ${note}${extra} noise 9000 3`, want), cents = 1200 * Math.log2(want / got);
  assert.ok(Math.abs(cents) < 12, `pluck ${note}${extra}: ${cents.toFixed(1)} cents off`);
}
for (const note of ['C3', 'F#3', 'A4', 'D6']) for (const text of [`tones ${note}:9000:3`, `tones 300:9000:3 play ${note}`]) {
  const cents = 1200 * Math.log2(heard(text) / midiHz(noteMidi(note)));
  assert.ok(Math.abs(cents) < 8, `${text}: ${cents.toFixed(1)} cents off`);
}
// Chords survive 15-bit rounding: measure each tone's level in the simulated sound against the ideal
for (const chord of ['C3 G3 E4 B4', 'C4 E4 G4', 'A3 C4 E4', 'C3 G3 C4']) {
  const art = compile(`tones ${chord.split(' ').map(n => `${n}:4000:2`).join(' ')}`);
  check(chord, `tones ${chord.split(' ').map(n => `${n}:4000:2`).join(' ')}`);
  for (const at of [0, 16000]) for (const n of chord.split(' ')) {
    let re = 0, im = 0; const w = 2 * Math.PI * midiHz(noteMidi(n)) / 8000, N = 4000;
    for (let i = 0; i < N; i++) { const h = 1 - Math.cos(2 * Math.PI * i / N); re += h * art.pcm[0][at + i] * Math.cos(w * i); im += h * art.pcm[0][at + i] * Math.sin(w * i); }
    const level = 2 * Math.hypot(re, im) / N, ideal = 4000 * Math.exp(-(at + N / 2) / 16000);
    assert.ok(level > ideal * .5 && level < ideal * 2, `${chord}: ${n} at ${at} is ${level.toFixed(0)}, expected ${ideal.toFixed(0)}`);
  }
}
for (let i = 0; i < 25; i++) { const t = surprise(rnd); check(`surprise ${i}\n${t}`, t); assert.ok(!compile(t).wild); }
for (const t of ['tones 300:30000:-1', 'drone 20 -2300 >> 11 noise 900', 'taps 5:-9 9:-9 >> 4 noise 9000', 'stereo mix\ntones 300:30000:2\npluck A3 noise 30000']) { assert.ok(compile(t).wild, t); check('tamed', tame(t)); assert.ok(!compile(tame(t)).wild); }
assert.equal(tame(PRESETS.Overflow), null);
const energy = (t, a, b) => compile(t).pcm[0].subarray(a, b).reduce((s, x) => s + x * x, 0);
assert.ok(energy('pluck A3 .8 1 noise 9000', 16000, 24000) > 3 * energy('pluck A3 noise 9000', 16000, 24000), 'bright strings ring longer');
assert.ok(energy('pluck A3 .8 .9 noise 9000', 4000, 8000) < energy('pluck A3 .8 1 noise 9000', 4000, 8000) / 9, 'ring shortens');
for (const d of ['kick', 'tom', 'snap', 'hat']) for (const extra of ['', ' .5 4', ' 2 .5', ' 4 20', ' .25 .1']) { const t = tame(`samples 3000\ndrum ${d} 9000${extra}`); check(t, t); }
check('rests', 'samples 2000\nframes 4\ntaps 7:-5 19:-6 >> 4 noise 9000 play {x ~}');
assert.deepEqual(compile('opus\nhello there').marks.map(m => m[0]), [0, 0, 2, 3, 5, 6, 7].filter((_, i) => i));
check('muted', 'mute drone 32 -9999 >> 11 noise 5\npluck A3 noise 900');
assert.ok(!compile(tame('tones 523:32735:1.6 1407:32735:.9 2890:32735:.5')).wild);
// No pile of tones may blow up, however awkward
for (let i = 0; i < 40; i++) {
  const t = `rate ${[4000, 8000, 22050][i % 3]}\ntones ${Array.from({length: 1 + i % 9}, () => `${(40 + rnd() ** 2 * 1800).toFixed(1)}:2000${rnd() < .3 ? '' : ':' + (.01 + rnd() * 8).toFixed(2)}`).join(' ')}`;
  assert.ok(tame(t) !== null, t); const loudest = Math.max(...compile(tame(t)).over); assert.equal(loudest, 0, t);
}
const gritty = tame('bits 9\nstereo mix\ntones C3:39:4 G3:31:5 E4:27:3 B4:20:6\ntones D4:23:7 F#4:20:2.5 A5:12:1.5');
assert.ok(!compile(gritty).wild && /C3:[2-9]\d:/.test(gritty), gritty);   // rings less, stays audible
// Low bit depth: rounding bias must not swamp the tones
for (const bits of [8, 9, 12]) {
  const t = `bits ${bits}\ntones C3:${2 ** bits / 10 | 0}:2 E4:${2 ** bits / 10 | 0}:2`, x = compile(t).pcm[0].subarray(0, 8000);
  check(t, t);
  assert.ok(Math.abs(x.reduce((a, b) => a + b) / 8000) < 2 ** bits / 16, `${t}: off centre`);
}
// Talking: the same bytes as speech.py, spelling, edits, and FLAC speech that the reference decoder agrees with
const spokenCodec = 'I{AY1} am{AE1 M} a{AH0} codec{K OW1 D EH2 K}. There{DH EH1 R} is{IH1 Z} no{N OW1} recording{R IH0 K AO1 R D IH0 NG} of{AH0 V} me{M IY1}.';
for (const [head, file] of [['talk', 'codec.opus'], ['talk buzz 0', 'secret.opus']]) assert.deepEqual(Buffer.from(compile(`${head}\n${spokenCodec}`).bytes), readFileSync(new URL(`gallery/${file}`, import.meta.url)), file);
for (const [word, said] of [['through', 'TH R UW1'], ['nation', 'N EY1 SH AH0 N'], ["don't", 'D OW1 N T'], ['7', 'S EH1 V AH0 N'], ['Café', sounds('cafe').join(' ')]]) assert.equal(sounds(word).join(' '), said, word);
for (const text of [PRESETS.Hello, PRESETS.Daisy, 'talk flac pitch 90 buzz 1\nOne{+3 x1.5 W AH1 N}, two? Three!\n']) {
  assert.equal(writeTalk(parseTalk(text)), text);
  check('talk', text.replace(/^talk( flac)?/, 'talk flac'));
  const a = compile(text);
  assert.ok(a.words.every((w, i) => w.to > w.from && (!i || w.from >= a.words[i - 1].to - 1e-9)) && a.seconds >= a.words.at(-1).to);
}
for (const extreme of ['pitch 400 speed 3 size .6 lively 3', 'pitch 50 speed .4 size 1.6 lively 0', 'buzz 0', 'buzz 1']) for (const kind of ['', 'flac ']) { const text = `talk ${kind}${extreme}\nShe sells zebras, yes?`; if (kind) check(extreme, text); else assert.ok(compile(text).bytes.length > 300); }
for (const env of ['attack .18 decay .25 sustain .75 release .5', 'decay .18 sustain .24 release .14', 'attack .01 decay .1 sustain 0 release .05', 'buzz 0 attack .2 release .6', 'pitch 380 size .65 attack .1 decay .15 sustain .3 release .2', 'pitch 55 size 1.55 attack .15 decay .3 sustain .5 release .4']) {
  const spoken = `talk flac ${env}\nHello world!`;
  assert.equal(writeTalk(parseTalk(spoken)), spoken);
  check(env, spoken);
  check(`${env} daisy`, `talk flac ${env}\nDaisy{D4 .9s B3 .9s} do{D3 1.2s}`);
  assert.ok(compile(`talk ${env}\nHello world!`).bytes.length > 200);
}
const rms = (arr, a, b) => Math.sqrt(arr.slice(a, b).reduce((s, v) => s + v * v, 0) / (b - a));
const swell = compile('talk flac attack .35\naah{AA1 x4}'), pluck = compile('talk flac decay .15 sustain .2\naah{AA1 x4}');
assert.ok(rms(swell.audio[0], 4200, 5200) > rms(swell.audio[0], 1300, 2200) * 2.5, 'attack swells up');
assert.ok(rms(pluck.audio[0], 1400, 2100) > rms(pluck.audio[0], 3800, 4800) * 2.5, 'decay drops to sustain');
assert.ok(compile('talk flac release .6\naah{AA1}').seconds > compile('talk flac\naah{AA1}').seconds + .45, 'release extends tail');
for (const [text, error] of [['talk\n', /Write some/], ['talk loud 3\nhi', /don't know "loud"/], ['talk\nhi{zz}', /isn't a note/], ['talk\n{+3} hi', /right after a word/], ['talk\n' + 'hello '.repeat(300), /under a minute/]]) assert.throws(() => compile(text), error, text.slice(0, 20));
console.log('ok');
