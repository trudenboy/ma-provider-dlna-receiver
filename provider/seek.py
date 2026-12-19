"""Prepare a single-use stream for a time seek without passing a URL to FFmpeg."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from music_assistant_models.enums import ContentType
from music_assistant_models.media_items.audio_format import AudioFormat

from music_assistant.helpers.ffmpeg import get_ffmpeg_stream

if TYPE_CHECKING:
    from collections.abc import AsyncGenerator

type Claim = tuple[str, str]


@dataclass
class PreparedSeek:
    """Hand the first decoded chunk and the remaining stream to a new owner once."""

    audio: AsyncGenerator[bytes]
    head: bytes
    previous: Claim | None
    selecting: bool = False
    superseded: bool = False
    playback_id: str | None = None
    consumer: Claim | None = None
    accepted: asyncio.Event = field(default_factory=asyncio.Event)


def audio_at(source: AsyncGenerator[bytes], seconds: int) -> AsyncGenerator[bytes]:
    """
    Read from a validated input stream and skip decoded samples up to the target.

    :param source: HTTP body from the provider's regular streaming path.
    :param seconds: Whole seconds from the beginning of this track.
    """
    # Output-side seeking works on pipes, including VBR files. Don't allow
    # FFmpeg to open nested network or file references from this input.
    return get_ffmpeg_stream(
        audio_input=source,
        input_format=AudioFormat(content_type=ContentType.UNKNOWN, codec_type=ContentType.UNKNOWN),
        output_format=AudioFormat(
            content_type=ContentType.WAV, sample_rate=48000, bit_depth=24, channels=2
        ),
        extra_input_args=["-protocol_whitelist", "pipe,fd"],
        extra_output_args=["-ss", str(seconds)],
    )
