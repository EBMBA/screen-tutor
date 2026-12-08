"""The ad's sound: voice-over (local Qwen3-TTS), a synthesized music bed and small sound effects.

It also decides the film's timeline: each scene lasts as long as its lines need, and every
visual event is a cue on a spoken line. ad.html reads timing-<lang>.json, render.mjs adds the mix.

    uv run python assets/video/soundtrack.py en      (then: node assets/video/render.mjs en)
    uv run python assets/video/soundtrack.py fr
    uv run python assets/video/soundtrack.py en --music=song.mp3   (your own music instead of the choir)
    uv run python assets/video/soundtrack.py en --film=golive   (the second film, scripted in golive.py)
    uv run python assets/video/soundtrack.py en --keep-timing      (a sound-only change: render.mjs then only
                                                                    puts the new sound on the cached picture)
"""

import json
import sys
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).parent
CACHE = HERE / ".cache"
RATE = 48000
NARRATOR, CLAIRE, TOM, TUTOR = "ryan", "serena", "aiden", "vivian"
INSTRUCT = {
    NARRATOR: "Upbeat, energetic narrator of a feel-good product ad: bright, lively pace, a big smile in the voice.",
    CLAIRE: "A friendly, experienced colleague giving a practical tip, relaxed and kind.",
    TOM: "A young new colleague asking a quick practical question, curious and relaxed.",
    TUTOR: "A warm, clear and helpful assistant answering briefly, with a smile.",
}

# lines that need their own tone
STYLE = {
    "intro": "Punchy, enthusiastic opening line of an ad: bright, energetic, playful, grabbing attention right away.",
    "again": "Light and amused, a little wry smile, matter-of-fact, not dramatic at all, no long pause.",
}

# scene: (minimum length, pause before the first line, hold after the last line)
SCENES = {
    "s1": (5.0, 0.6, 0.6), "s2": (5.6, 1.2, 0.7), "s3": (6.5, 0.4, 0.7), "s4": (5.4, 0.4, 1.0),
    "s5": (8.0, 0.3, 0.6), "s5b": (6.0, 0.3, 1.8), "s6": (4.6, 0.5, 0.9), "s7": (5.0, 0.5, 2.0),
}
# (scene, cue, speaker, pause after, English, French)
LINES = [
    ("s1", "intro", NARRATOR, 0.0, "Every team has a Claire. The one who knows how the software really works.",
     "Chaque équipe a sa Claire. Celle qui sait vraiment comment marche le logiciel."),
    ("s2", "explains", NARRATOR, 0.3, "So every day, she explains it.", "Alors, chaque jour, elle réexplique."),
    ("s2", "again", NARRATOR, 0.0, "Again, and again.", "Encore, et encore."),
    ("s3", "record", NARRATOR, 0.4, "With Screen Tutor, Claire does it once, explaining it out loud.",
     "Avec Screen Tutor, Claire le fait une fois, en l'expliquant à voix haute."),
    ("s3", "claire", CLAIRE, 0.0, "Training invoices: tax code V-zero, cost center sixty-two hundred.",
     "Pour les formations : code TVA V zéro, centre de coût six mille deux cents."),
    ("s4", "writes", NARRATOR, 0.0, "Claude turns her clicks and her words into a step-by-step tutorial.",
     "Claude transforme ses clics et ses mots en tuto, étape par étape."),
    ("s5", "follow", NARRATOR, 0.3, "Then Tom, the new hire, follows it on his own invoices.",
     "Ensuite, Tom, le nouvel arrivant, le suit sur ses propres factures."),
    ("s5", "shows", NARRATOR, 0.2, "Screen Tutor adapts to his case, and shows him where to click.",
     "Screen Tutor s'adapte à son vrai dossier, et lui montre où cliquer."),
    ("s5", "move", NARRATOR, 1.7, "He makes the move himself.", "C'est lui qui fait le geste."),
    ("s5", "learns", NARRATOR, 0.0, "So he learns.", "Alors, il apprend."),
    ("s5b", "ask", NARRATOR, 0.3, "And any day, he can just ask.", "Et chaque jour, il peut simplement demander."),
    ("s5b", "tomq", TOM, 0.3, "Which cost center for a training invoice?",
     "Quel centre de coût pour une facture de formation ?"),
    ("s5b", "reply", TUTOR, 0.0, "Sixty-two hundred. That's what Claire's tutorial says.",
     "Six mille deux cents, d'après le tuto de Claire."),
    ("s6", "library", NARRATOR, 0.0, "One library per team: finance, HR, sales.",
     "Une bibliothèque par équipe : finance, RH, ventes."),
    ("s7", "end", NARRATOR, 0.0, "Screen Tutor. Record it once. Teach everyone.",
     "Screen Tutor. Enregistre une fois. Transmets à tous."),
]
# when Claire speaks, at the earliest (the cursor has reached the VAT field by then)
EARLIEST = {"claire": 3.4, "tomq": 1.6}


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as f:
        data = np.frombuffer(f.readframes(f.getnframes()), dtype=np.int16).astype(np.float32) / 32767
        rate = f.getframerate()
    return np.interp(np.arange(0, len(data), rate / RATE), np.arange(len(data)), data).astype(np.float32)


def write_wav(path: Path, audio: np.ndarray, channels: int = 1) -> None:
    with wave.open(str(path), "wb") as f:
        f.setnchannels(channels)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())


def expected_length(text: str) -> float:
    return 0.068 * len(text) + 0.6  # seconds, at the model's own pace


FILM = "ad"  # which film's script: this file's (ad), or golive.py's


def tag(lang: str) -> str:
    return lang if FILM == "ad" else f"{FILM}-{lang}"


def use_film(name: str) -> None:
    """Swaps in another film's script (golive.py) for the voices, the timeline and the effects."""
    global FILM, SCENES, LINES, EARLIEST, STYLE, effects
    if name == "ad":
        return
    import importlib
    film = importlib.import_module(name)
    FILM, SCENES, LINES, EARLIEST, STYLE = name, film.SCENES, film.LINES, film.EARLIEST, film.STYLE
    INSTRUCT.update(film.INSTRUCT)
    kit = sys.modules[__name__]
    effects = lambda duration, cues, scenes: film.effects(duration, cues, scenes, kit)  # noqa: E731


def voice_lines(lang: str) -> dict[str, np.ndarray]:
    """Each line once; a line already spoken is reused (delete .cache to say it again)."""
    folder = CACHE / f"vo-{tag(lang)}"
    folder.mkdir(parents=True, exist_ok=True)
    model, out = None, {}
    for scene, cue, speaker, _, en, fr in LINES:
        text = fr if lang == "fr" else en
        path = folder / f"{cue}.wav"
        meta = folder / f"{cue}.txt"
        too_long = path.exists() and len(read_wav(path)) / RATE > expected_length(text) * 2.5  # only a runaway take
        instruct = STYLE.get(cue, INSTRUCT[speaker])
        if not path.exists() or meta.read_text() != f"{speaker}|{instruct}|{text}" or too_long:
            if model is None:
                from mlx_audio.tts.utils import load_model
                model = load_model("mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-bf16")
            expected = expected_length(text)  # the model sometimes rambles on or pauses: then try again
            for attempt in range(6):
                chunks = model.generate_custom_voice(
                    text=text, speaker=speaker, language="French" if lang == "fr" else "English",
                    instruct=instruct, temperature=0.75, max_tokens=int(12 * expected * 1.8) + 12)
                audio = np.concatenate([np.asarray(c.audio, dtype=np.float32) for c in chunks])
                if len(audio) / model.sample_rate <= expected * 1.3:
                    break
                print(f"[voice] {cue}: {len(audio) / model.sample_rate:.1f} s, too long, again")
            with wave.open(str(path), "wb") as f:
                f.setnchannels(1)
                f.setsampwidth(2)
                f.setframerate(model.sample_rate)
                f.writeframes((np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes())
            meta.write_text(f"{speaker}|{instruct}|{text}")
            print(f"[voice] {cue}: {len(audio) / model.sample_rate:.1f} s")
        out[cue] = trim(read_wav(faster(path)))
    return out


TEMPO = 1.18  # a brisker read, same pitch, to match the music


def faster(path: Path) -> Path:
    import subprocess
    fast = path.with_suffix(".fast.wav")
    if not fast.exists() or fast.stat().st_mtime < path.stat().st_mtime:
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(path), "-af", f"atempo={TEMPO}", str(fast)], check=True)
    return fast


def trim(audio: np.ndarray, floor: float = 0.01) -> np.ndarray:
    loud = np.flatnonzero(np.abs(audio) > floor)
    if not len(loud):
        return audio
    return audio[max(loud[0] - int(0.03 * RATE), 0): loud[-1] + int(0.12 * RATE)]


def timeline(voices: dict[str, np.ndarray]) -> dict:
    cues, starts, t = {}, {}, 0.0
    for scene, (minimum, lead, hold) in SCENES.items():
        starts[scene] = t
        cursor = t + lead
        for s, cue, _, pause, *_ in LINES:
            if s != scene:
                continue
            at = max(cursor, t + EARLIEST.get(cue, 0))
            length = len(voices[cue]) / RATE
            cues[cue], cues[f"{cue}_end"] = round(at, 3), round(at + length, 3)
            cursor = at + length + pause
            if cue == "again":  # "Again… and again.": the second word comes a little past the middle
                cues["again2"] = round(at + length * 0.52, 3)
        t = max(t + minimum, cursor + hold)
    return {"scenes": {k: round(v, 3) for k, v in starts.items()}, "cues": cues, "duration": round(t, 3)}


# ---- music: the a cappella song (acappella.py), or a track of your own with --music FILE ----

def music(duration: float, scenes: dict, track: str | None = None) -> np.ndarray:
    if track:  # any file ffmpeg reads; it is faded out at the end of the film
        import subprocess
        raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", track, "-f", "f32le", "-ac", "2", "-ar", str(RATE), "-"],
                             capture_output=True, check=True).stdout
        audio = np.frombuffer(raw, dtype=np.float32).reshape(-1, 2)[: int(duration * RATE)]
        audio = np.pad(audio, ((0, int(duration * RATE) - len(audio)), (0, 0)))
        fade = int(2.0 * RATE)
        audio[-fade:] *= np.linspace(1, 0, fade)[:, None]
        return audio / max(np.abs(audio).max(), 1e-6)
    from acappella import song
    return song(duration, scenes, CACHE)


def note(midi: float) -> float:
    return 440 * 2 ** ((midi - 69) / 12)


def place(track: np.ndarray, sound: np.ndarray, at: float, gain: float = 1.0) -> None:
    i = int(at * RATE)
    if i >= len(track):
        return
    j = min(len(track), i + len(sound))
    track[i:j] += gain * sound[: j - i]


# ---- small sound effects on the picture's events ----

def click_sound() -> np.ndarray:
    n = int(0.03 * RATE)
    noise = np.random.default_rng(7).normal(0, 1, n).astype(np.float32)
    return np.diff(noise, prepend=0) * np.exp(-np.arange(n) / RATE * 300) * 0.5


def pop_sound(pitch: float) -> np.ndarray:
    n = int(0.16 * RATE)
    tt = np.arange(n) / RATE
    freq = pitch * (1 + 0.6 * np.exp(-tt * 40))
    return (np.sin(2 * np.pi * np.cumsum(freq) / RATE) * np.exp(-tt * 28)).astype(np.float32) * 0.35


def chime(base: float) -> np.ndarray:
    n = int(1.6 * RATE)
    tt = np.arange(n) / RATE
    sig = sum(np.sin(2 * np.pi * base * h * tt) * np.exp(-tt * (2.5 + h)) / h for h in (1, 2.01, 3.02, 4.1))
    return (sig * 0.3).astype(np.float32)


def stamp_sound() -> np.ndarray:
    n = int(0.12 * RATE)
    tt = np.arange(n) / RATE
    thud = np.sin(2 * np.pi * (90 + 120 * np.exp(-tt * 50)) * tt) * np.exp(-tt * 35)
    paper = np.random.default_rng(3).normal(0, 1, n) * np.exp(-tt * 60) * 0.25
    return (0.6 * thud + paper).astype(np.float32)


def effects(duration: float, cues: dict, scenes: dict) -> np.ndarray:
    """Matches the events in ad.html (same cue arithmetic)."""
    track = np.zeros(int(duration * RATE), dtype=np.float32)
    for k, at in enumerate([0.25, 1.05, 1.85, 2.65]):  # the four question bubbles
        place(track, pop_sound(620 + 90 * k), scenes["s2"] + at, 0.8)
    s3 = scenes["s3"]
    for at in (0.9, 1.6, 2.4, 3.2):  # Claire's clicks
        place(track, click_sound(), s3 + at)
    place(track, click_sound(), cues["claire_end"] + 0.35)
    s4 = scenes["s4"]
    for k in range(4):  # each step printed onto the tutorial
        place(track, stamp_sound(), s4 + 1.0 + k * 0.55, 0.7)
    place(track, chime(note(77)), cues["writes_end"] + 0.15, 0.5)
    click_at = cues["move_end"] - 0.1
    place(track, click_sound(), click_at)
    place(track, click_sound(), click_at + 1.7)
    place(track, chime(note(81)), click_at + 1.8, 0.6)
    place(track, pop_sound(700), cues["tomq"] - 0.1, 0.8)
    place(track, pop_sound(820), cues["reply"] - 0.1, 0.8)
    place(track, stamp_sound(), cues["reply_end"] + 0.3, 0.6)
    for scene in ("s1", "s2", "s3", "s4", "s5", "s5b", "s6", "s7"):  # headlines stamped on screen
        place(track, stamp_sound(), scenes[scene] + 0.35, 0.45)
    return track


def mix(lang: str, track: str | None = None, keep_timing: bool = False) -> Path:
    voices = voice_lines(lang)
    saved = HERE / f"timing-{tag(lang)}.json"
    if keep_timing and saved.exists():
        # a sound-only change: the picture keeps its timeline, each line keeps its start
        timing = json.loads(saved.read_text())
        starts = sorted(v for k, v in timing["cues"].items() if not k.endswith("_end"))
        for cue, audio in voices.items():
            at, end = timing["cues"][cue], timing["cues"][cue] + len(audio) / RATE
            following = [s for s in starts if s > at + 0.01] + [timing["duration"]]
            if end > following[0] + 0.05:
                print(f"[warning] {cue} now runs {end - following[0]:.1f} s into what follows; "
                      "run without --keep-timing to re-time the film")
    else:
        timing = timeline(voices)
        saved.write_text(json.dumps(timing, indent=1))
    duration, cues, scenes = timing["duration"], timing["cues"], timing["scenes"]

    n = int(duration * RATE)
    vo = np.zeros(n, dtype=np.float32)
    for cue, audio in voices.items():
        place(vo, audio / max(np.abs(audio).max(), 1e-6) * 0.85, cues[cue])
    bed = music(duration, scenes, track)
    # duck the music under the voice (smoothed envelope of the voice)
    env = np.convolve(np.abs(vo), np.ones(int(0.3 * RATE)) / int(0.3 * RATE), mode="same")
    duck = 1 - 0.6 * np.clip(env * 12, 0, 1)
    bed = bed * (0.5 * duck)[:, None]
    fx = effects(duration, cues, scenes) * 0.45
    stereo = bed + (vo + fx)[:, None]
    stereo /= max(np.abs(stereo).max() / 0.95, 1)
    out = CACHE / f"mix-{tag(lang)}.wav"
    write_wav(out, stereo.reshape(-1), channels=2)
    print(f"[mix] {out} ({duration:.1f} s)")
    return out


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    own = next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--music=")), None)
    use_film(next((a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("--film=")), "ad"))
    mix(args[0] if args else "en", own, keep_timing="--keep-timing" in sys.argv)
