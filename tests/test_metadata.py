"""Tests for DLNA metadata parsing and playback-time helpers."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, cast

import pytest
from music_assistant_models.streamdetails import StreamMetadata

from provider.metadata import (
    clear_playback,
    freeze_elapsed,
    is_live_stream,
    parse_didl_metadata,
    parse_duration,
    position_for,
)
from provider.models import RendererInstance
from provider.renderer import UPnPRenderer
from provider.ssdp import SSDPAdvertiser


def _instance() -> RendererInstance:
    """Create a renderer instance without network resources."""
    return RendererInstance(
        player_id="player_kitchen",
        player_name="Kitchen",
        renderer=cast("UPnPRenderer", cast("Any", object())),
        ssdp=cast("SSDPAdvertiser", cast("Any", object())),
    )


def test_parse_didl_metadata_extracts_supported_fields() -> None:
    """A valid DIDL item exposes sender metadata to Music Assistant."""
    metadata = """\
<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/"
 xmlns:dc="http://purl.org/dc/elements/1.1/"
 xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">
  <item>
    <dc:title>Example Track</dc:title>
    <upnp:artist>Example Artist</upnp:artist>
    <upnp:album>Example Album</upnp:album>
    <upnp:albumArtURI>http://media.local/cover.jpg</upnp:albumArtURI>
    <res duration="01:02:03.500">http://media.local/track.flac</res>
  </item>
</DIDL-Lite>
"""

    assert parse_didl_metadata(metadata) == {
        "title": "Example Track",
        "artist": "Example Artist",
        "album": "Example Album",
        "image_url": "http://media.local/cover.jpg",
        "duration": "01:02:03.500",
    }


def test_parse_didl_metadata_preserves_escaped_title() -> None:
    """XML entities are decoded exactly once by the DIDL parser."""
    metadata = """\
<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/"
 xmlns:dc="http://purl.org/dc/elements/1.1/">
  <item><dc:title>Simon &amp; Garfunkel</dc:title></item>
</DIDL-Lite>
"""

    assert parse_didl_metadata(metadata)["title"] == "Simon & Garfunkel"


def test_parse_didl_metadata_rejects_oversized_document() -> None:
    """Oversized DIDL is rejected whole instead of parsing a truncated document."""
    metadata = "<title>must-not-survive</title>" + (" " * (64 * 1024))

    assert parse_didl_metadata(metadata) == {
        "title": None,
        "artist": None,
        "album": None,
        "image_url": None,
        "duration": None,
    }


def test_parse_didl_metadata_rejects_malformed_xml() -> None:
    """Malformed sender metadata does not break transport setup."""
    assert parse_didl_metadata("<DIDL-Lite><item>") == {
        "title": None,
        "artist": None,
        "album": None,
        "image_url": None,
        "duration": None,
    }


def test_parse_duration_accepts_upnp_formats() -> None:
    """UPnP duration formats are converted to whole seconds."""
    assert parse_duration("01:02:03.500") == 3723
    assert parse_duration("02:03") == 123
    assert parse_duration("45.9") == 45
    assert parse_duration("invalid") is None


@pytest.mark.parametrize(
    "value",
    [
        "-1",
        "nan",
        "inf",
        "1e309",
        "1e3",
        "00:60:00",
        "00:00:60",
        "00:-1:01",
        "0:00:04.2/2",
        "0:00:04.0/0",
        "0:00:04.5/2",
        "9" * 5000 + ":00:00",
    ],
    ids=lambda value: value[:25],
)
def test_invalid_duration_never_enables_seeking(value: str) -> None:
    """Invalid or unbounded durations must not turn a live stream into a finite track."""
    assert parse_duration(value) is None


def test_parse_duration_uses_whole_seconds_without_rounding_up() -> None:
    """A fractional duration must not round into the next second."""
    assert parse_duration("0:00:59.99999999999999999") == 59
    assert parse_duration("100:00:05.1/2") == 360005


def test_metadata_describes_the_selected_resource() -> None:
    """The selected URI determines duration and format among alternate resources."""
    metadata = """\
<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/"
 xmlns:dc="http://purl.org/dc/elements/1.1/"
 xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">
  <item>
    <dc:title>AudioBroadcast</dc:title>
    <upnp:class>object.item.audioItem.musicTrack</upnp:class>
    <res protocolInfo="http-get:*:application/vnd.apple.mpegurl:*">https://example.org/hls</res>
    <res protocolInfo="http-get:*:audio/flac:*" duration="0:10:05">https://example.org/song</res>
  </item>
</DIDL-Lite>"""
    track = parse_didl_metadata(metadata, "https://example.org/song")
    assert track["duration"] == "0:10:05"
    assert not is_live_stream("https://example.org/song", track)
    assert is_live_stream(
        "https://example.org/hls", parse_didl_metadata(metadata, "https://example.org/hls")
    )
    assert parse_didl_metadata(metadata, "https://example.org/other")["duration"] is None


@pytest.mark.parametrize("kind", ["audioItem.audioBroadcast", "videoItem.videoBroadcast"])
def test_broadcast_class_overrides_duration(kind: str) -> None:
    """A broadcast may supply the duration of the song currently on air."""
    metadata = f"""\
<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/"
 xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">
  <item><upnp:class>object.item.{kind}</upnp:class>
    <res duration="0:03:15">https://example.org/live</res>
  </item>
</DIDL-Lite>"""
    assert is_live_stream("https://example.org/live", parse_didl_metadata(metadata))


@pytest.mark.parametrize("extension", [".m3u", ".M3U8", ".pls"])
def test_playlist_detection_uses_only_the_url_path(extension: str) -> None:
    """Playlist URLs remain unseekable when the sender adds a query or fragment."""
    assert is_live_stream(f"https://example.org/list{extension}?id=1#part", {})
    assert not is_live_stream(f"https://example.org/song?from=list{extension}", {})


def test_invalid_metadata_is_not_logged(caplog: pytest.LogCaptureFixture) -> None:
    """A malformed document may contain private resource URLs."""
    with caplog.at_level("INFO"):
        parse_didl_metadata("<item>https://example.org/private")
    assert "example.org" not in caplog.text


def test_position_for_clamps_elapsed_to_duration() -> None:
    """Reported position advances from its offset but never exceeds duration."""
    instance = _instance()
    instance.elapsed_offset = 60
    instance.play_start_time = 100.0
    instance.current_metadata = {"duration": "00:01:30"}

    assert position_for(instance, now=140.0) == (90, 90)


def test_freeze_elapsed_and_clear_playback() -> None:
    """Pause freezes progress and stop clears only transient playback state."""
    instance = _instance()
    instance.play_start_time = 100.0
    instance.elapsed_offset = 10
    instance.stream_metadata = StreamMetadata(title="Track", duration=180)
    instance.metadata_dirty = True

    freeze_elapsed(instance, now=125.9)

    state = cast("Any", instance)
    assert state.elapsed_offset == 35
    assert state.play_start_time is None

    clear_playback(instance)

    assert state.elapsed_offset == 0
    assert state.play_start_time is None
    assert state.stream_metadata is None
    assert state.metadata_dirty is False


def test_clear_playback_forgets_a_pending_seek_and_duplicate_detection() -> None:
    """A new track must not inherit a pending offset or ignore a matching seek."""
    instance = replace(_instance(), pending_seek=23, last_seek=(23, 100.0), elapsed_offset=23)
    clear_playback(instance)
    assert instance.pending_seek is None
    assert instance.last_seek is None
    assert position_for(instance) == (0, 0)
