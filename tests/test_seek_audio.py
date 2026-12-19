"""Exercise DLNA time seeks through Music Assistant's real FFmpeg pipeline."""

from __future__ import annotations

import io
import shutil
import wave
from collections.abc import AsyncGenerator

import pytest

from provider.seek import audio_at

_RATE = 48_000
_SAMPLE_BYTES = 3
_CHANNELS = 2


def _tone(frequency: int) -> bytes:
    """Build one second of square-wave PCM with distinct left and right samples."""
    half_period = _RATE // (2 * frequency)
    high = b"\x00\x00\x04\x00\x00\x02" * half_period
    low = b"\x00\x00\xfc\x00\x00\xfe" * half_period
    return (high + low) * frequency


async def _source(pcm: bytes) -> AsyncGenerator[bytes]:
    """Feed a fresh, non-seekable WAV stream in chunks unaligned with sample frames."""
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as writer:
        writer.setparams((_CHANNELS, _SAMPLE_BYTES, _RATE, 0, "NONE", ""))
        writer.writeframes(pcm)
    buffer.seek(0)
    while chunk := buffer.read(8191):
        yield chunk


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="FFmpeg required for audio seeks")
async def test_audio_at_forward_then_backward() -> None:
    """A second seek must replay from its absolute target, including earlier samples."""
    first, middle, last = _tone(200), _tone(400), _tone(800)
    original = first + middle + last

    for seconds, expected in ((2, last), (1, middle + last)):
        stream = audio_at(_source(original), seconds)
        output = io.BytesIO(b"".join([chunk async for chunk in stream]))
        with wave.open(output, "rb") as reader:
            assert reader.getframerate() == _RATE
            assert reader.getsampwidth() == _SAMPLE_BYTES
            assert reader.getnchannels() == _CHANNELS
            # A streaming WAV header cannot declare the final number of frames.
            pcm = reader.readframes(3 * _RATE)
        assert len(pcm) == len(expected)
        assert pcm == expected
