"""Microphone in its own process: waits for a line on stdin, then streams 16-bit mono PCM
on stdout until killed. The parent kills it instead of stopping the stream, because
PortAudio's stop can deadlock with CoreAudio on macOS. The first stderr line reports
"MIC:<name>" or "ERR:<message>"."""

import sys

import sounddevice as sd


def find_input(name: str) -> int:
    inputs = [(i, d["name"]) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]
    for index, device in inputs:
        if name.lower() in device.lower():
            return index
    raise RuntimeError(f"Microphone \"{name}\" not found. Microphones: {', '.join(d for _, d in inputs)}")


def main() -> None:
    rate, mic = int(sys.argv[1]), (sys.argv[2] if len(sys.argv) > 2 else "")
    if not sys.stdin.readline():
        return
    out = sys.stdout.buffer

    def on_audio(data, frames, time, status) -> None:
        out.write(bytes(data))
        out.flush()

    try:
        device = find_input(mic) if mic else None
        stream = sd.RawInputStream(device=device, samplerate=rate, channels=1, dtype="int16",
                                   callback=on_audio)
        stream.start()
        name = sd.query_devices(stream.device, "input")["name"]
    except Exception as exc:
        print(f"ERR:{exc}", file=sys.stderr, flush=True)
        return
    print(f"MIC:{name}", file=sys.stderr, flush=True)
    sys.stdin.read()  # parked until the parent kills this process


if __name__ == "__main__":
    main()
