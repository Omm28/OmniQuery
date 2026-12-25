"""The film's soundtrack, synthesised: python assets/ad/soundtrack.py out.wav (needs numpy). 120 bpm; cuts fall on beats."""
import sys, wave
import numpy as np

SR, DUR, BEAT = 48000, 39.0, 0.5
N = int(SR * (DUR + 1)); rng = np.random.default_rng(7)
dry, wet = np.zeros((N, 2)), np.zeros((N, 2))
hz = lambda m: 440 * 2 ** ((m - 69) / 12)

def put(sig, at, gain=1.0, pan=0.0, send=0.0):
    i = int(at * SR); sig = sig[: max(0, N - i)]
    st = np.stack([sig * np.cos((pan + 1) * np.pi / 4), sig * np.sin((pan + 1) * np.pi / 4)], 1) * gain * 1.414
    dry[i:i + len(sig)] += st; wet[i:i + len(sig)] += st * send

def T(d): return np.arange(int(d * SR)) / SR
def env(t, a, d): return np.minimum(1, t / a) * np.exp(-np.maximum(0, t - a) / d)
def smooth(x, hzcut):  # one-pole low-pass, done as an FFT filter
    f = np.fft.rfftfreq(len(x), 1 / SR); return np.fft.irfft(np.fft.rfft(x) / np.sqrt(1 + (f / hzcut) ** 4), len(x))

def kick():
    t = T(.34); return np.sin(2 * np.pi * (47 * t + 13 * (1 - np.exp(-t * 34)) * .34)) * env(t, .002, .11) + rng.normal(size=len(t)) * np.exp(-t * 500) * .2
def hat(d=.03):
    t = T(.12); n = rng.normal(size=len(t)); return (n - smooth(n, 7500)) * env(t, .001, d)
def clap():
    t = T(.3); n = rng.normal(size=len(t)); n = smooth(n, 5200) - smooth(n, 900); return n * (env(t, .001, .07) + .6 * np.where(t > .012, np.exp(-(t - .012) / .012), 0))
def bass(m, d=.42):
    t = T(d); f = hz(m); x = sum(np.sin(2 * np.pi * f * k * t) / k ** 1.7 for k in (1, 2, 3, 4)); return np.tanh(x * 1.2) * env(t, .006, d * .5) * np.minimum(1, (d - t) / .02)
def pluck(m, d=.7):
    t = T(d); f = hz(m); return np.sin(2 * np.pi * f * t + 1.5 * np.exp(-t * 17) * np.sin(4 * np.pi * f * t)) * env(t, .002, .17)
def pad(ms, d):
    t = T(d + .8); a = np.minimum(1, t / .35) * np.minimum(1, np.maximum(0, d + .8 - t) / .8); out = np.zeros(len(t))
    for m in ms:
        for det in (-.05, .05): out += sum(np.sin(2 * np.pi * hz(m + det) * k * t + k * m) / k ** 2 for k in (1, 2, 3, 5))
    return out * a / len(ms)
def click():
    t = T(.09); return np.sin(2 * np.pi * 1900 * t) * env(t, .0005, .006) * .7 + np.sin(2 * np.pi * 240 * t) * env(t, .001, .02)
def bell(m):
    t = T(1.6); f = hz(m); return sum(a * np.sin(2 * np.pi * f * r * t) * np.exp(-t * dd) for a, r, dd in ((1, 1, 3), (.5, 2.76, 5), (.25, 5.4, 9)))
def whoosh(d, up=True):
    t = T(d); n = rng.normal(size=len(t)); lo, hi = smooth(n, 500), smooth(n, 5000); x = t / d if up else 1 - t / d; return (lo * (1 - x) + (hi - lo) * x) * x ** 2.2 * np.minimum(1, (d - t) / .015)
def boom(d=2.2):
    t = T(d); return np.sin(2 * np.pi * (38 * t + 22 * (1 - np.exp(-t * 7)) / 7 * 2)) * env(t, .004, .6)

CH = [([53, 57, 60, 64], 29), ([57, 60, 64, 67], 33), ([48, 55, 60, 64], 24), ([55, 59, 62, 69], 31)]  # Fmaj7 Am7 C G
def stamp(at, g=1.0):
    put(boom(1.2), at, .75 * g); put(clap(), at, .5 * g, send=.3); put(kick(), at, .9 * g); put(click(), at, .6 * g)
def groove(a, b, full=True, lead=True, g=1.0):
    for i in range(int(round((b - a) / BEAT))):
        at = a + i * BEAT; notes, root = CH[int(at // 2) % 4]; beat = i % 4
        put(kick(), at, .66 * g); put(hat(), at + .25, .14 * g, .15); put(hat(.012), at + .375, .06 * g, -.25)
        if full and beat % 2: put(clap(), at, .22 * g, send=.18)
        for off, v in ((0, .32), (.25, .2)): put(bass(root + 12, .24), at + off, v * g)
        if lead:
            for j in range(4): put(pluck(notes[(i * 4 + j * 3) % 4] + (12 if (i + j) % 3 else 24)), at + j * .125, .08 * g * (1 if j % 2 == 0 else .6), (-.45, .45)[j % 2], .35)
        if beat == 0: put(pad(notes, min(2, b - at)), at, .10 * g, send=.4)

put(pad([45, 52, 57, 60], 3), 0, .10, send=.6); put(boom(1.6), 0, .3)
for k in range(4): put(pluck((57, 60, 64, 67)[k]), .1 + k * .07, .15, send=.5)
put(bell(76), 1.25, .10, send=.6); put(kick(), 1.25, .35)
# The question is typed; then the private parts are covered.
put(pad([53, 57, 60, 64], 5), 3, .10, send=.5)
for k in range(38): put(click(), 3.18 + k * 2.05 / 38 + rng.uniform(-.008, .008), .09 + rng.uniform(0, .04), rng.uniform(-.2, .2))
for at in (6.1, 6.62): put(whoosh(.25), at - .1, .16); put(kick(), at + .1, .5); put(pluck(52, .5), at + .1, .2, send=.3)
put(pluck(69), 7, .16, send=.5); put(whoosh(.8), 7.75, .22)
put(boom(), 8.5, .6); groove(8.5, 11.5, full=False)
groove(11.5, 14.5, lead=False)
for at in (13.5, 13.68): put(kick(), at, .5); put(pluck(45, .4), at, .25)  # the name and the address bounce off the line
put(whoosh(1), 14.2, .20); stamp(15.28)
put(pad([48, 55, 60, 64], 1.7), 15.3, .10, send=.6)
groove(17, 21); put(whoosh(.5), 16.5, .12)
put(boom(2), 21, .6); put(pad([50, 57, 60, 65], 2), 21, .13, send=.7); put(bell(74), 21.5, .09, send=.6)
groove(23, 30, g=.9)
for k in range(16): put(click(), 31.5 + k * .04 + .15, .18, (-.4, .4)[k % 2])
put(boom(1.4), 30, .4); put(pad([53, 57, 60, 64], 4.4), 30, .11, send=.5)
for b in np.arange(30, 34.5, .5): put(kick(), b, .4)
put(pluck(72), 32, .18, send=.5); put(pluck(65), 32.5, .2, send=.5); put(kick(), 32.5, .5); put(whoosh(.7), 33.8, .2)
put(boom(3), 34.5, .6); put(pad([48, 55, 60, 64, 67], 3.6), 34.5, .14, send=.8)
for k, m in enumerate((72, 76, 79, 84)): put(pluck(m, 1.2), 34.6 + k * .125, .17, (-.3, .3)[k % 2], .7)
for k in range(26): put(click(), 35.5 + k * 1.4 / 26, .06)
put(bell(84), 37, .07, send=.7)

# A short room, made of decaying noise.
t = T(1.5); room = np.stack([smooth(rng.normal(size=len(t)), 4200) * np.exp(-t / .32) for _ in (0, 1)], 1); L = 1 << 22
for c in (0, 1): dry[:, c] += np.fft.irfft(np.fft.rfft(wet[:, c], L) * np.fft.rfft(room[:, c], L), L)[:N] * .035
x = dry[: int(SR * DUR)]; fade = np.minimum(1, (DUR - np.arange(len(x)) / SR) / 1.2)[:, None]
x = np.tanh(x * 1.1) * fade; x = x / np.abs(x).max() * .9
with wave.open(sys.argv[1], "wb") as w: w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x * 32767).astype("<i2").tobytes())
