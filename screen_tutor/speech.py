import os
import queue
import re
import subprocess
import sys
import tempfile
import threading
import wave
from collections.abc import Iterator
from pathlib import Path
from typing import Protocol

import numpy as np


class Voice(Protocol):
    name: str
    sample_rate: int

    def warm_up(self) -> None: ...

    def stream(self, text: str) -> Iterator[np.ndarray]:
        """Yields float32 mono audio chunks at sample_rate, as soon as they are ready."""
        ...


def _missing(extra: str) -> RuntimeError:
    return RuntimeError(f"Voix non installée : lance `uv sync --extra {extra}`")


class SayVoice:
    """macOS system voice through `say`: local, free, instant, robotic unless a Premium voice is installed."""

    name = "say"
    sample_rate = 22050

    def __init__(self, voice: str | None = None):
        self.voice = voice

    def warm_up(self) -> None:
        if self.voice and not voice_exists(self.voice):
            raise RuntimeError(f"voix macOS inconnue : {self.voice!r} (liste : say -v '?')")

    def stream(self, text: str) -> Iterator[np.ndarray]:
        with tempfile.NamedTemporaryFile(suffix=".wav") as f:
            cmd = ["say", *(["-v", self.voice] if self.voice else []), "-o", f.name,
                   "--file-format=WAVE", f"--data-format=LEI16@{self.sample_rate}", "-f", "-"]
            # Text through stdin: a sentence starting with "-" would otherwise read as an option.
            subprocess.run(cmd, input=text.encode(), check=True, capture_output=True)
            with wave.open(f.name) as w:
                pcm = np.frombuffer(w.readframes(w.getnframes()), np.int16)
        yield pcm.astype(np.float32) / 32767


class QwenVoice:
    """Qwen3-TTS 0.6B on MLX: local, natural, streamed (first sound in ~0.3 s on an M1 Pro)."""

    name = "qwen"
    MODEL = "mlx-community/Qwen3-TTS-12Hz-0.6B-CustomVoice-bf16"
    SPEAKERS = ("serena", "vivian", "uncle_fu", "ryan", "aiden", "ono_anna", "sohee", "eric", "dylan")

    def __init__(self, voice: str | None = None, language: str | None = None):
        self.speaker = (voice or "serena").lower()
        self.language = {"fr": "French", "en": "English"}.get(language or "", "French")
        self.sample_rate = 24000
        self._model = None

    def warm_up(self) -> None:
        if self.speaker not in self.SPEAKERS:
            raise RuntimeError(f"voix qwen inconnue : {self.speaker!r} (choix : {', '.join(self.SPEAKERS)})")
        if self._model is None:
            try:
                from mlx_audio.tts.utils import load_model
            except ImportError:
                raise _missing("qwen-tts") from None
            self._model = load_model(self.MODEL)
            self.sample_rate = self._model.sample_rate

    def stream(self, text: str) -> Iterator[np.ndarray]:
        self.warm_up()
        for result in self._model.generate_custom_voice(
                text=text, speaker=self.speaker, language=self.language,
                stream=True, streaming_interval=0.4):
            yield np.asarray(result.audio, dtype=np.float32)


class ElevenLabsVoice:
    """ElevenLabs Flash v2.5 through the API: the most natural, ~0.2 s to first sound, paid."""

    name = "elevenlabs"
    sample_rate = 24000
    URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice}/stream"
    DEFAULT_VOICE = "21m00Tcm4TlvDq8ikWAM"  # premade "Rachel", multilingual with Flash v2.5

    def __init__(self, voice: str | None = None):
        self.voice = voice or os.environ.get("ELEVENLABS_VOICE_ID", self.DEFAULT_VOICE)
        self.api_key = os.environ.get("ELEVENLABS_API_KEY")

    def warm_up(self) -> None:
        try:
            import httpx  # noqa: F401
        except ImportError:
            raise _missing("elevenlabs") from None
        if not self.api_key:
            raise RuntimeError("ElevenLabs a besoin de la variable d'environnement ELEVENLABS_API_KEY")

    def stream(self, text: str) -> Iterator[np.ndarray]:
        import httpx
        with httpx.stream(
                "POST", self.URL.format(voice=self.voice),
                params={"output_format": f"pcm_{self.sample_rate}"},
                headers={"xi-api-key": self.api_key},
                json={"text": text, "model_id": "eleven_flash_v2_5"}, timeout=30) as resp:
            resp.raise_for_status()
            leftover = b""
            for data in resp.iter_bytes():
                data = leftover + data
                cut = len(data) - len(data) % 2
                leftover = data[cut:]
                if cut:
                    yield np.frombuffer(data[:cut], np.int16).astype(np.float32) / 32767


TTS_ENGINES = ("qwen", "say", "elevenlabs")


def make_voice(engine: str, voice: str | None = None, language: str | None = None) -> Voice:
    if engine == "say" and not voice and language == "en" and voice_exists("Samantha"):
        voice = "Samantha"  # the system voice may be another language's
    if engine == "qwen":
        return QwenVoice(voice, language)
    if engine == "say":
        return SayVoice(voice)
    if engine == "elevenlabs":
        return ElevenLabsVoice(voice)
    raise ValueError(f"Voix inconnue : {engine} (choix : {', '.join(TTS_ENGINES)})")


class Speaker:
    """Speaks sentences in order as they arrive; stop() cuts at once.

    Generation runs on one thread (MLX models are tied to the thread that loaded them);
    the sound plays in a separate process that stop() can kill instantly.
    """

    def __init__(self, voice: Voice, on_ready=None, on_audio_start=None):
        self.voice = voice
        self.on_audio_start = on_audio_start  # called once per answer, at its first sound
        self._texts: queue.Queue = queue.Queue()
        self._generation = 0
        self._sounded = -1
        self._player: subprocess.Popen | None = None
        self._lock = threading.Lock()
        threading.Thread(target=self._loop, args=(on_ready,), daemon=True).start()

    def say(self, text: str) -> None:
        self._texts.put((self._generation, spoken(text)))

    def stop(self) -> None:
        with self._lock:
            self._generation += 1
            while not self._texts.empty():
                try:
                    self._texts.get_nowait()
                except queue.Empty:
                    break
            if self._player is not None:
                self._player.kill()
                self._player = None
        # Next answer should not wait for the player to boot.
        threading.Thread(target=self._ensure_player, daemon=True).start()

    def _ensure_player(self) -> subprocess.Popen:
        with self._lock:
            if self._player is None or self._player.poll() is not None:
                self._player = subprocess.Popen(
                    [sys.executable, "-m", "screen_tutor.player", str(self.voice.sample_rate)],
                    stdin=subprocess.PIPE)
            return self._player

    def _loop(self, on_ready) -> None:
        try:
            self.voice.warm_up()
            self._ensure_player()
            if on_ready:
                on_ready(None)
        except Exception as exc:
            if on_ready:
                on_ready(exc)
            return
        while True:
            generation, text = self._texts.get()
            try:
                for chunk in self.voice.stream(text):
                    if generation != self._generation:
                        break
                    self._play(generation, chunk)
            except Exception as exc:
                print(f"[erreur] voix {self.voice.name} : {exc}")

    def _play(self, generation: int, chunk: np.ndarray) -> None:
        pcm = (np.clip(chunk, -1, 1) * 32767).astype(np.int16).tobytes()
        if generation != self._generation:
            return
        player = self._ensure_player()
        try:
            player.stdin.write(pcm)
            player.stdin.flush()
            if self._sounded != generation:
                self._sounded = generation
                if self.on_audio_start:
                    self.on_audio_start()
        except (BrokenPipeError, ValueError):
            pass  # killed by stop()


def voice_exists(voice: str) -> bool:
    out = subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout
    return any(line.startswith(voice) for line in out.splitlines())


_TIMECODE = re.compile(r"\b(\d{1,2}):(\d{2}):(\d{2})[:;.](\d{2})\b")


def _unit(n: int, word: str) -> str:
    return f"{n} {word}{'s' if n > 1 else ''}"


def _units() -> tuple[str, str, str, str]:
    from .i18n import t
    return t("units")


def spoken(text: str) -> str:
    """Text as it should sound: a timecode "01:01:14:24" becomes "1 heure 1 minute 14 secondes" (or English).

    The voice would otherwise read every digit; frames are dropped, nobody says them aloud.
    """
    def say_timecode(m: re.Match) -> str:
        hour, minute, second, zero = _units()
        h, mi, s = int(m[1]), int(m[2]), int(m[3])
        parts = [_unit(n, w) for n, w in ((h, hour), (mi, minute), (s, second)) if n]
        return " ".join(parts) or zero

    return _TIMECODE.sub(say_timecode, text)
