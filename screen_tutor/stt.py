import os
from pathlib import Path
from typing import Protocol


class Transcriber(Protocol):
    name: str

    def warm_up(self) -> None: ...

    def transcribe(self, wav: Path, hint: str = "") -> str:
        """hint: words likely in the question (e.g. the app name), for engines that take one."""
        ...


def _missing(extra: str) -> RuntimeError:
    return RuntimeError(f"Moteur non installé : lance `uv sync --extra {extra}`")


class ParakeetTranscriber:
    """NVIDIA Parakeet TDT v3 on MLX: fastest locally, 25 European languages."""

    name = "parakeet"
    MODEL = "mlx-community/parakeet-tdt-0.6b-v3"

    def __init__(self):
        self._model = None

    def warm_up(self) -> None:
        if self._model is None:
            try:
                from parakeet_mlx import from_pretrained
            except ImportError:
                raise _missing("parakeet") from None
            self._model = from_pretrained(self.MODEL)

    def transcribe(self, wav: Path, hint: str = "") -> str:
        self.warm_up()
        return self._model.transcribe(wav).text.strip()


class WhisperTranscriber:
    """Whisper large-v3-turbo on MLX: local, 99 languages."""

    name = "whisper"
    MODEL = "mlx-community/whisper-large-v3-turbo"

    def __init__(self, language: str | None = None):
        self.language = language

    def warm_up(self) -> None:
        try:
            import mlx.core as mx
            from mlx_whisper.transcribe import ModelHolder
        except ImportError:
            raise _missing("whisper") from None
        # Same cache and dtype that mlx_whisper.transcribe uses.
        ModelHolder.get_model(self.MODEL, mx.float16)

    def transcribe(self, wav: Path, hint: str = "") -> str:
        import mlx_whisper
        result = mlx_whisper.transcribe(
            str(wav), path_or_hf_repo=self.MODEL, language=self.language,
            initial_prompt=hint or None,
            # Whisper invents text over silence; drop those segments.
            condition_on_previous_text=False, hallucination_silence_threshold=1.0,
        )
        return result["text"].strip()


class VoxtralTranscriber:
    """Mistral Voxtral through the API: best French accuracy, needs MISTRAL_API_KEY."""

    name = "voxtral"
    URL = "https://api.mistral.ai/v1/audio/transcriptions"

    def __init__(self, language: str | None = None):
        self.language = language
        self.model = os.environ.get("SCREEN_TUTOR_VOXTRAL_MODEL", "voxtral-mini-latest")
        self.api_key = os.environ.get("MISTRAL_API_KEY")

    def warm_up(self) -> None:
        try:
            import httpx  # noqa: F401
        except ImportError:
            raise _missing("voxtral") from None
        if not self.api_key:
            raise RuntimeError("Voxtral a besoin de la variable d'environnement MISTRAL_API_KEY")

    def transcribe(self, wav: Path, hint: str = "") -> str:
        import httpx
        data = {"model": self.model}
        if self.language:
            data["language"] = self.language
        with wav.open("rb") as f:
            resp = httpx.post(
                self.URL, headers={"Authorization": f"Bearer {self.api_key}"},
                data=data, files={"file": (wav.name, f, "audio/wav")}, timeout=60,
            )
        resp.raise_for_status()
        return resp.json()["text"].strip()


ENGINES = ("parakeet", "whisper", "voxtral")


def make_transcriber(engine: str, language: str | None = None) -> Transcriber:
    if engine == "parakeet":
        return ParakeetTranscriber()
    if engine == "whisper":
        return WhisperTranscriber(language)
    if engine == "voxtral":
        return VoxtralTranscriber(language)
    raise ValueError(f"Moteur inconnu : {engine} (choix : {', '.join(ENGINES)})")
