"""Plays raw 16-bit mono PCM from stdin. Run as its own process so it can be cut instantly
(kill) and never shares PortAudio with the microphone, which refreshes it on every recording."""

import sys

import sounddevice as sd


def main() -> None:
    rate = int(sys.argv[1])
    with sd.RawOutputStream(samplerate=rate, channels=1, dtype="int16", latency="low") as out:
        while chunk := sys.stdin.buffer.read1(4096):
            if len(chunk) % 2:
                chunk += sys.stdin.buffer.read(1)
            out.write(chunk)


if __name__ == "__main__":
    main()
