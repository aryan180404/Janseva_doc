"""WAV in and out, using only the standard library."""
from __future__ import annotations

import io
import wave
from dataclasses import dataclass

SAMPLE_RATE = 16_000
MAX_SECONDS = 30
# 30 s of 16 kHz mono 16-bit audio is 960 000 bytes; the rest is room for header chunks.
MAX_UPLOAD_BYTES = SAMPLE_RATE * 2 * MAX_SECONDS + 64 * 1024


class BadAudio(ValueError):
    pass


@dataclass(frozen=True)
class Wav:
    pcm: bytes  # little-endian signed 16-bit mono
    sample_rate: int


def parse_wav(data: bytes) -> Wav:
    """Accept only what the contract allows: 16 kHz mono 16-bit PCM, at most 30 s."""
    try:
        with wave.open(io.BytesIO(data), "rb") as reader:
            channels = reader.getnchannels()
            width = reader.getsampwidth()
            rate = reader.getframerate()
            frames = reader.getnframes()
            if (channels, width, rate) != (1, 2, SAMPLE_RATE):
                raise BadAudio(
                    f"audio must be 16 kHz mono 16-bit WAV, got {rate} Hz, "
                    f"{channels} channel(s), {width * 8}-bit"
                )
            if frames == 0:
                raise BadAudio("audio is empty")
            if frames > SAMPLE_RATE * MAX_SECONDS:
                raise BadAudio(f"audio is longer than {MAX_SECONDS} seconds")
            pcm = reader.readframes(frames)
    except (wave.Error, EOFError) as exc:
        raise BadAudio("audio is not a readable PCM WAV file") from exc
    if len(pcm) != frames * 2:
        raise BadAudio("audio is truncated")
    return Wav(pcm, rate)


def encode_wav(pcm: bytes, sample_rate: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(sample_rate)
        writer.writeframes(pcm)
    return buffer.getvalue()
