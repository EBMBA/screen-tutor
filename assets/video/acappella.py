"""A joyful a cappella bed: a small choir sung by formant synthesis, body percussion and shouts.

Every voice is a glottal pulse train through vowel formants (ooh, aah, ba, da, doum), with vibrato,
a little jitter and three slightly detuned, slightly late singers per part, so it sounds like a group.
The shouts ("Hey!", "Yeah!") are spoken by several Qwen3-TTS voices layered together.
"""

from pathlib import Path

import numpy as np
from scipy.signal import butter, lfilter

RATE = 48000
BPM = 116
BEAT = 60 / BPM
BAR = 4 * BEAT
EIGHTH = BEAT / 2

VOWELS = {  # (frequency, bandwidth, gain) of the first formants
    "a": [(800, 80, 1.0), (1150, 90, 0.5), (2900, 120, 0.25), (3900, 130, 0.1)],
    "o": [(450, 70, 1.0), (800, 80, 0.45), (2830, 100, 0.12)],
    "u": [(325, 50, 1.0), (700, 60, 0.3), (2530, 170, 0.06)],
    "e": [(400, 60, 1.0), (1900, 90, 0.35), (2600, 120, 0.2)],
    "m": [(280, 60, 1.0), (1000, 200, 0.05)],  # a hum, lips closed
}
# D major: D, A, Bm, G (the four-chord lift of a happy pop song)
CHORDS = [(50, [62, 66, 69, 74]), (45, [61, 64, 69, 73]), (47, [62, 66, 71, 74]), (43, [62, 67, 71, 74])]
SCALE = [62, 64, 66, 67, 69, 71, 73, 74, 76, 78, 79, 81, 83, 85, 86]
# the hook, two bars of eighth notes: (note or None, syllable)
HOOK = [(74, "ba"), (None, ""), (76, "da"), (74, "ba"), (None, ""), (71, "da"), (74, "ba"), (None, ""),
        (78, "ba"), (76, "da"), (74, "ba"), (None, ""), (71, "da"), (None, ""), (69, "doo"), (None, "")]


def hz(midi: float) -> float:
    return 440 * 2 ** ((midi - 69) / 12)


def envelope(n: int, attack: float, release: float) -> np.ndarray:
    env = np.ones(n, dtype=np.float32)
    a, r = min(int(attack * RATE), n), min(int(release * RATE), n)
    if a:
        env[:a] = np.linspace(0, 1, a) ** 1.5
    if r:
        env[-r:] *= np.linspace(1, 0, r) ** 1.2
    return env


def resonate(x: np.ndarray, freq: float, bandwidth: float) -> np.ndarray:
    r = np.exp(-np.pi * bandwidth / RATE)
    theta = 2 * np.pi * freq / RATE
    return lfilter([1 - r], [1, -2 * r * np.cos(theta), r * r], x)


def glottal(freq: np.ndarray, seed: int) -> np.ndarray:
    """A Rosenberg-like glottal pulse train, differentiated (what lips radiate), plus breath."""
    phase = np.cumsum(freq) / RATE % 1.0
    open_part = 0.6
    pulse = np.where(phase < open_part, np.sin(np.pi * phase / open_part) ** 2, 0.0)
    source = np.diff(pulse, prepend=0.0)
    breath = np.random.default_rng(seed).normal(0, 0.012, len(freq))
    return (source + breath).astype(np.float32)


def sing(midi: float, length: float, vowel: str = "a", to_vowel: str | None = None, consonant: str = "",
         voice: str = "alto", seed: int = 0, vibrato: float = 0.35) -> np.ndarray:
    n = max(int(length * RATE), 64)
    t = np.arange(n) / RATE
    rng = np.random.default_rng(seed)
    wobble = np.interp(t, np.linspace(0, length, 6), rng.normal(0, 0.06, 6))  # slow pitch drift, in semitones
    vib = vibrato * np.clip((t - 0.18) / 0.25, 0, 1) * np.sin(2 * np.pi * (5.2 + rng.uniform(-.4, .4)) * t)
    scoop = -0.6 * np.exp(-t * 28)  # singers slide up into the note
    freq = hz(midi) * 2 ** ((wobble + vib + scoop) / 12)
    source = glottal(freq, seed)
    scale = {"bass": 0.9, "tenor": 0.97, "alto": 1.06, "soprano": 1.14}[voice]

    def through(v: str) -> np.ndarray:
        return sum(g * resonate(source, f * scale, bw) for f, bw, g in VOWELS[v])

    out = through(vowel)
    if to_vowel:
        mix = np.clip(t / max(length * 0.7, 1e-3), 0, 1)
        out = out * (1 - mix) + through(to_vowel) * mix
    attack = 0.012 if consonant else 0.09
    out = out * envelope(n, attack, min(0.08, length * 0.4))
    if consonant in ("b", "d"):  # a plosive: closed, a small burst, then the vowel opens
        burst_n = int(0.012 * RATE)
        burst = rng.normal(0, 1, burst_n) * np.exp(-np.arange(burst_n) / RATE * 400)
        b, a = butter(2, [300 / (RATE / 2), (1200 if consonant == "b" else 4000) / (RATE / 2)], "band")
        out[:burst_n] += 0.15 * lfilter(b, a, burst)
    return (out / 12).astype(np.float32)


def group(midi: float, length: float, voices: int = 3, seed: int = 0, **kw) -> tuple[np.ndarray, np.ndarray]:
    """One part sung by a few people: detuned by cents, a few milliseconds apart, spread in stereo."""
    pad = int(0.03 * RATE)
    n = int(length * RATE) + pad
    left, right = np.zeros(n, np.float32), np.zeros(n, np.float32)
    rng = np.random.default_rng(seed)
    for k in range(voices):
        cents = rng.uniform(-9, 9)
        delay = int(rng.uniform(0, 0.022) * RATE)
        sound = sing(midi + cents / 100, length, seed=seed * 13 + k, **kw)
        pan = (k / max(voices - 1, 1)) - 0.5 if voices > 1 else 0
        end = min(n, delay + len(sound))
        left[delay:end] += sound[: end - delay] * (0.5 - pan * 0.6)
        right[delay:end] += sound[: end - delay] * (0.5 + pan * 0.6)
    return left, right


def place(track: np.ndarray, sound, at: float, gain: float = 1.0) -> None:
    """track is (n, 2); sound is mono or a (left, right) pair."""
    if not isinstance(sound, tuple):
        sound = (sound, sound)
    i = int(at * RATE)
    if i < 0 or i >= len(track):
        return
    for ch, s in enumerate(sound):
        j = min(len(track), i + len(s))
        track[i:j, ch] += gain * s[: j - i]


# ---- body percussion ----

def band(x: np.ndarray, low: float, high: float) -> np.ndarray:
    b, a = butter(2, [low / (RATE / 2), min(high, RATE / 2 - 100) / (RATE / 2)], "band")
    return lfilter(b, a, x)


def clap(seed: int) -> tuple[np.ndarray, np.ndarray]:
    """A room of people clapping: several claps, each with the triple flutter of a real one."""
    n = int(0.25 * RATE)
    left, right = np.zeros(n, np.float32), np.zeros(n, np.float32)
    rng = np.random.default_rng(seed)
    for k in range(6):
        delay = int(rng.uniform(0, 0.018) * RATE)
        m = n - delay
        tt = np.arange(m) / RATE
        noise = rng.normal(0, 1, m)
        flutter = sum(np.exp(-np.clip(tt - d, 0, None) * 180) * (tt >= d) for d in (0, 0.008, 0.016))
        body = band(noise, 900 + rng.uniform(-200, 300), 2600) * (flutter + 0.25 * np.exp(-tt * 25))
        pan = rng.uniform(-0.8, 0.8)
        left[delay:] += body * (0.5 - pan / 2)
        right[delay:] += body * (0.5 + pan / 2)
    return left * 0.22, right * 0.22


def snap(seed: int) -> np.ndarray:
    n = int(0.08 * RATE)
    tt = np.arange(n) / RATE
    noise = np.random.default_rng(seed).normal(0, 1, n)
    return (band(noise, 2000, 6000) * np.exp(-tt * 120) * 0.5).astype(np.float32)


def mouth_kick(seed: int) -> np.ndarray:
    """A beatboxed kick: a lip 'b' over a short falling hum."""
    n = int(0.22 * RATE)
    tt = np.arange(n) / RATE
    body = np.sin(2 * np.pi * np.cumsum(60 + 90 * np.exp(-tt * 35)) / RATE) * np.exp(-tt * 14)
    lips = band(np.random.default_rng(seed).normal(0, 1, n), 200, 900) * np.exp(-tt * 160) * 0.5
    return ((body + lips) * 0.8).astype(np.float32)


def mouth_hat(seed: int) -> np.ndarray:
    n = int(0.07 * RATE)
    tt = np.arange(n) / RATE
    noise = np.random.default_rng(seed).normal(0, 1, n)
    return (band(noise, 5000, 11000) * np.exp(-tt * 70) * 0.35).astype(np.float32)


# ---- shouts, spoken by several people at once ----

def shouts(cache: Path) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    words = {"hey": "Hey!", "yeah": "Yeah!", "woo": "Woo-hoo!"}
    speakers = ["serena", "vivian", "ryan", "aiden", "dylan", "eric"]
    folder = cache / "shouts"
    folder.mkdir(parents=True, exist_ok=True)
    model = None
    out = {}
    for key, text in words.items():
        left = right = None
        for k, speaker in enumerate(speakers):
            path = folder / f"{key}-{speaker}.npy"
            if not path.exists():
                if model is None:
                    from mlx_audio.tts.utils import load_model
                    model = load_model("mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-bf16")
                audio = np.concatenate([np.asarray(c.audio, np.float32) for c in model.generate_custom_voice(
                    text=text, speaker=speaker, language="English", max_tokens=30,
                    instruct="Shout this one word with joy and excitement, like a crowd cheering at a party.")])
                audio = np.interp(np.arange(0, len(audio), model.sample_rate / RATE), np.arange(len(audio)), audio)
                np.save(path, audio[: int(1.2 * RATE)].astype(np.float32))
            audio = np.load(path)
            loud = np.flatnonzero(np.abs(audio) > 0.02)
            if len(loud):
                audio = audio[max(loud[0] - 200, 0): loud[-1] + 2000]
            audio = audio / max(np.abs(audio).max(), 1e-6)
            delay = int(k * 0.007 * RATE)
            pan = (k / (len(speakers) - 1)) - 0.5
            if left is None:
                size = int(1.4 * RATE)
                left, right = np.zeros(size, np.float32), np.zeros(size, np.float32)
            end = min(len(left), delay + len(audio))
            left[delay:end] += audio[: end - delay] * (0.5 - pan * 0.7)
            right[delay:end] += audio[: end - delay] * (0.5 + pan * 0.7)
        out[key] = (left / len(speakers) * 1.6, right / len(speakers) * 1.6)
    return out


# ---- the arrangement ----

def diatonic_below(midi: int, steps: int = 2) -> int:
    i = min(range(len(SCALE)), key=lambda k: abs(SCALE[k] - midi))
    return SCALE[max(i - steps, 0)]


def song(duration: float, scenes: dict, cache: Path) -> np.ndarray:
    """Stereo (n, 2). Sections follow the film: hum and snaps, then the groove, then the big finish."""
    n = int(duration * RATE)
    track = np.zeros((n, 2), np.float32)
    grid = lambda t: round(t / BAR) * BAR  # noqa: E731  sections start on a bar line
    groove_at, finale_at = grid(scenes["s3"]), grid(scenes["s7"])
    build_at = grid(scenes["s2"])
    cheer = shouts(cache)
    bars = int(duration / BAR) + 1
    for b in range(bars):
        start = b * BAR
        if start >= duration:
            break
        root, chord = CHORDS[b % 4]
        finale = start >= finale_at
        if finale and start >= finale_at + BAR:
            break
        energy = 1.0 if start >= groove_at else (0.6 if start >= build_at else 0.35)
        # the choir: ooh in the verse, opening to aah in the groove
        vowel, to = ("u", None) if start < groove_at else ("o", "a")
        for k, m in enumerate(chord[:3]):
            part = ["tenor", "alto", "soprano"][k]
            place(track, group(m, BAR + 0.15, voices=3, seed=b * 10 + k, vowel=vowel, to_vowel=to, voice=part,
                               vibrato=0.25), start, 0.55 * energy)
        # bass: doum, doum-doum
        if start >= build_at:
            for idx in (0, 3, 4, 6):
                place(track, group(root, EIGHTH * (1.6 if idx in (0, 4) else 0.9), voices=2, seed=b * 50 + idx,
                                   vowel="m" if idx % 2 else "u", consonant="d", voice="bass", vibrato=0.0),
                      start + idx * EIGHTH, 0.9 * energy)
        # body percussion
        for idx in range(8):
            at = start + idx * EIGHTH
            if start < groove_at:
                if idx in (2, 6):
                    place(track, snap(b * 8 + idx), at, 0.5 + 0.4 * energy)
            else:
                if idx in (0, 4) or (idx == 5 and b % 2):
                    place(track, mouth_kick(b * 8 + idx), at, 0.9)
                if idx in (2, 6):
                    place(track, clap(b * 8 + idx), at, 1.0)
                if idx % 2 == 1:
                    place(track, mouth_hat(b * 8 + idx), at, 0.55)
        # the hook: ba-da-ba, with a third below
        if groove_at <= start < finale_at:
            half = (b % 2) * 8
            for idx in range(8):
                m, syllable = HOOK[half + idx]
                if m is None:
                    continue
                length = EIGHTH * (1.8 if syllable == "doo" else 0.85)
                kw = dict(vowel="u" if syllable == "doo" else "a", consonant=syllable[0], vibrato=0.1)
                at = start + idx * EIGHTH
                place(track, group(m, length, voices=2, seed=b * 70 + idx, voice="soprano", **kw), at, 0.75)
                place(track, group(diatonic_below(m), length, voices=2, seed=b * 90 + idx, voice="alto", **kw), at, 0.45)
    # cheers on the big moments
    place(track, cheer["hey"], groove_at - 0.05, 0.9)
    place(track, cheer["hey"], grid(scenes["s5"]) - 0.05, 0.7)
    # the finish: a big, open D chord, everybody, then a last cheer
    for k, m in enumerate([50, 57, 62, 66, 69, 74, 78]):
        part = ["bass", "tenor", "tenor", "alto", "alto", "soprano", "soprano"][k]
        place(track, group(m, max(duration - finale_at - BAR, 1.5), voices=3, seed=900 + k, vowel="o", to_vowel="a",
                           voice=part, vibrato=0.4), finale_at + BAR, 0.5)
    place(track, cheer["yeah"], finale_at + BAR - 0.05, 0.8)
    place(track, cheer["woo"], finale_at + BAR * 1.6, 0.45)
    fade = int(1.5 * RATE)
    track[-fade:] *= np.linspace(1, 0, fade)[:, None]
    return track / max(np.abs(track).max(), 1e-6)
