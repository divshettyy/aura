"""Replay the recorder on a short local audio sample, without starting Aura."""

from __future__ import annotations

import argparse
import json
import math
import wave
from importlib.resources import files
from pathlib import Path

import numpy as np
import yaml

from .listener import FRAME, MIN_SPEECH_RMS, RATE, Recorder, rms

MAX_SAMPLES = 60 * RATE


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as src:
        if (src.getnchannels(), src.getsampwidth(), src.getframerate(), src.getcomptype()) != (
            1,
            2,
            RATE,
            "NONE",
        ):
            raise ValueError("use a 16 kHz mono, 16-bit PCM WAV")
        count = src.getnframes()
        if not 0 < count <= MAX_SAMPLES:
            raise ValueError("choose a non-empty WAV up to 60 seconds long")
        raw = src.readframes(count + 1)
        if len(raw) != count * 2:
            raise ValueError("audio data is incomplete")
        return np.frombuffer(raw, dtype="<i2")


def demo() -> np.ndarray:
    tone = 2400 * np.sin(2 * np.pi * 440 * np.arange(10 * FRAME) / RATE)
    return np.pad(tone.astype(np.int16), (8 * FRAME, 16 * FRAME))


def replay(samples: np.ndarray, noise_floor: float) -> dict:
    if not 0 <= noise_floor <= 32768 or not math.isfinite(noise_floor):
        raise ValueError("noise floor must be a finite RMS level between 0 and 32768")
    if samples.ndim != 1 or samples.dtype != np.dtype("<i2") or not 0 < len(samples) <= MAX_SAMPLES:
        raise ValueError("expected up to 60 seconds of mono int16 samples")
    cfg = yaml.safe_load(files("aura").joinpath("default_config.yaml").read_text(encoding="utf-8"))[
        "voice"
    ]
    recorder = Recorder(cfg["silence_seconds"], cfg["max_command_seconds"])
    chunks = [samples[i : i + FRAME] for i in range(0, len(samples), FRAME)]
    frames = iter(chunks)
    seen = 0

    def next_frame():
        nonlocal seen
        frame = next(frames, None)
        if frame is not None:
            seen += len(frame)
        return frame

    audio = recorder.record(next_frame, noise_floor)
    threshold = max(noise_floor * 3, MIN_SPEECH_RMS)
    loud = [i * FRAME for i, chunk in enumerate(chunks) if rms(chunk) > threshold]
    first_missed = next((start for start in loud if start >= seen), None)

    def ms(n):
        return round(1000 * n / RATE, 3) if n is not None else None

    return {
        "input_ms": ms(len(samples)),
        "threshold_rms": threshold,
        "detected": audio is not None,
        "first_loud_ms": ms(loud[0] if loud else None),
        "kept_from_ms": ms(seen - len(audio) if audio is not None else None),
        "stopped_ms": ms(seen),
        "first_loud_after_stop_ms": ms(first_missed),
        "full_scale_samples": int(np.count_nonzero((samples == 32767) | (samples == -32768))),
    }


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="use a generated 440 Hz tone")
    source.add_argument("wav", nargs="?", type=Path, help="local WAV, up to 60 seconds")
    parser.add_argument("--noise-floor", type=float, default=0, help="room noise RMS in PCM units")
    args = parser.parse_args(argv)
    try:
        result = replay(demo() if args.demo else read_wav(args.wav), args.noise_floor)
    except (OSError, wave.Error, EOFError, ValueError) as exc:
        parser.error(str(exc) or "invalid or truncated WAV")
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
