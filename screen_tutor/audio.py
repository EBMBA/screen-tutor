import subprocess
import sys
import threading
import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000


class Recorder:
    """Records a microphone (the system default unless named), 16 kHz mono, between start() and stop().

    The microphone lives in a child process (mic_process) that is killed to stop,
    never stopped: PortAudio's stop can deadlock with CoreAudio. A fresh process also
    sees the current device list (AirPods connecting or leaving). The next one is
    spawned ahead of time, so start() only has to open the device.
    """

    def __init__(self, mic: str | None = None):
        self.mic = mic or ""
        self._proc: subprocess.Popen | None = None
        self._next = self._spawn()
        self._chunks: list[bytes] = []
        self._reader: threading.Thread | None = None

    def _spawn(self) -> subprocess.Popen:
        return subprocess.Popen(
            [sys.executable, "-m", "screen_tutor.mic_process", str(SAMPLE_RATE), self.mic],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

    @property
    def recording(self) -> bool:
        return self._proc is not None

    def start(self) -> str:
        """Starts recording and returns the microphone's name."""
        proc, self._next = self._next, None
        if proc.poll() is not None:
            proc = self._spawn()
        proc.stdin.write(b"go\n")
        proc.stdin.flush()
        status = proc.stderr.readline().decode().strip()
        if not status.startswith("MIC:"):
            proc.kill()
            self._next = self._spawn()
            raise RuntimeError(status.removeprefix("ERR:") or "the microphone did not start")
        self._proc = proc
        self._chunks = []
        self._reader = threading.Thread(target=self._read, args=(proc, self._chunks), daemon=True)
        self._reader.start()
        return status.removeprefix("MIC:")

    @staticmethod
    def _read(proc: subprocess.Popen, chunks: list[bytes]) -> None:
        while data := proc.stdout.read1(65536):
            chunks.append(data)

    def stop(self) -> np.ndarray:
        if self._proc is None:
            return np.zeros(0, np.float32)
        self._proc.kill()
        self._reader.join(timeout=2)
        self._proc.wait()
        self._proc = None
        self._next = self._spawn()
        data = b"".join(self._chunks)
        data = data[: len(data) - len(data) % 2]
        return np.frombuffer(data, np.int16).astype(np.float32) / 32767


def is_dead(samples: np.ndarray) -> bool:
    """Exact zeros throughout: a quiet room still has noise, a dead microphone has none."""
    return len(samples) > 0 and not np.any(samples)


def has_speech(samples: np.ndarray, min_voiced_seconds: float = 0.15) -> bool:
    """Energy gate: the STT engines invent words ("Yeah.") on silent clips.

    The threshold follows the quietest frames, but stays within fixed bounds: a clip
    filled with speech has no quiet frames to measure the room's noise from.
    """
    frame = int(0.03 * SAMPLE_RATE)
    n = len(samples) // frame
    if n == 0:
        return False
    rms = np.sqrt((samples[: n * frame].reshape(n, frame) ** 2).mean(axis=1))
    threshold = np.clip(3 * np.percentile(rms, 5), 0.004, 0.008)
    return (rms > threshold).sum() * 0.03 >= min_voiced_seconds


def write_wav(samples: np.ndarray, path: Path) -> Path:
    pcm = (np.clip(samples, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(SAMPLE_RATE)
        f.writeframes(pcm.tobytes())
    return path
