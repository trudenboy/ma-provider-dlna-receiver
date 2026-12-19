"""DIDL-Lite parsing and playback-time helpers."""

from __future__ import annotations

import logging
import re
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlsplit

from .models import RendererInstance

LOGGER = logging.getLogger(__name__)

_MAX_DIDL_CHARS = 64 * 1024
_UPNP_TIME = re.compile(r"\+?([0-9]+(?::[0-5][0-9]){0,2})(?:\.([0-9]+)(?:/([0-9]+))?)?")
_PLAYLIST_TYPES = {
    "application/vnd.apple.mpegurl",
    "application/x-mpegurl",
    "audio/mpegurl",
    "audio/x-mpegurl",
    "audio/x-scpls",
}
_EMPTY_METADATA: dict[str, str | None] = {
    "title": None,
    "artist": None,
    "album": None,
    "image_url": None,
    "duration": None,
}


def parse_didl_metadata(metadata: str | None, uri: str | None = None) -> dict[str, str | None]:
    """
    Read sender metadata and the resource selected by the control point.

    :param metadata: DIDL-Lite document from SetAVTransportURI.
    :param uri: CurrentURI, used to distinguish alternate versions of the same item.
    """
    result = _EMPTY_METADATA.copy()
    if not metadata:
        return result
    if len(metadata) > _MAX_DIDL_CHARS:
        LOGGER.info("DIDL metadata rejected: document exceeds %d chars", _MAX_DIDL_CHARS)
        return result

    lowered = metadata.lower()
    if "<!doctype" in lowered or "<!entity" in lowered:
        LOGGER.info("DIDL metadata rejected: DOCTYPE/ENTITY declaration present")
        return result

    try:
        root = ET.fromstring(metadata)  # noqa: S314
    except ET.ParseError:
        LOGGER.info("Invalid DIDL-Lite metadata")
        return result

    namespace = {
        "dc": "http://purl.org/dc/elements/1.1/",
        "upnp": "urn:schemas-upnp-org:metadata-1-0/upnp/",
        "didl": "urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/",
    }
    item = root.find("didl:item", namespace)
    if item is None:
        item = root

    title = item.find("dc:title", namespace)
    if title is not None and title.text:
        result["title"] = title.text

    artist = item.find("upnp:artist", namespace)
    if artist is None:
        artist = item.find("dc:creator", namespace)
    if artist is not None and artist.text:
        result["artist"] = artist.text

    album = item.find("upnp:album", namespace)
    if album is not None and album.text:
        result["album"] = album.text

    artwork = item.find("upnp:albumArtURI", namespace)
    if artwork is not None and artwork.text:
        result["image_url"] = artwork.text

    if item_class := item.findtext("upnp:class", namespaces=namespace):
        result["upnp_class"] = item_class.strip()

    resources = item.findall("didl:res", namespace)
    for resource in resources:
        if uri and len(resources) > 1 and (resource.text or "").strip() != uri:
            continue
        if duration := resource.get("duration"):
            result["duration"] = duration
        protocol = resource.get("protocolInfo", "").split(":", 3)
        if len(protocol) == 4:
            result["mime_type"] = protocol[2].partition(";")[0].strip().lower()
        break

    return result


def is_live_stream(uri: str, metadata: dict[str, str | None]) -> bool:
    """Exclude broadcasts and playlists even if a sender supplied a track duration."""
    item_class = (metadata.get("upnp_class") or "").lower()
    return (
        item_class.startswith(
            ("object.item.audioitem.audiobroadcast", "object.item.videoitem.videobroadcast")
        )
        or metadata.get("mime_type") in _PLAYLIST_TYPES
        or urlsplit(uri).path.lower().endswith((".m3u", ".m3u8", ".pls"))
    )


def parse_duration(value: str | None, *, require_hours: bool = False) -> int | None:
    """
    Convert a non-negative time to whole seconds without rounding.

    :param value: UPnP time with optional decimal or rational fractional seconds.
    :param require_hours: Require H+:MM:SS for Seek. DIDL also accepts MM:SS and seconds.
    """
    if not value:
        return None
    match = _UPNP_TIME.fullmatch(value.strip())
    if not match:
        return None
    whole, numerator, denominator = match.groups()
    parts = whole.split(":")
    if require_hours and len(parts) != 3:
        return None
    try:
        if denominator is not None and int(numerator) >= int(denominator):
            return None
        seconds = 0
        for part in parts:
            seconds = seconds * 60 + int(part)
    except ValueError:
        # Python rejects unbounded integer strings from an untrusted sender.
        return None
    return seconds


def position_for(instance: RendererInstance, now: float | None = None) -> tuple[int, int]:
    """Return elapsed time and duration for a renderer instance."""
    elapsed = instance.elapsed_offset
    if instance.play_start_time is not None:
        current_time = time.time() if now is None else now
        elapsed += int(current_time - instance.play_start_time)

    duration = instance.stream_metadata.duration if instance.stream_metadata else None
    if duration is None:
        duration = parse_duration((instance.current_metadata or {}).get("duration"))
    duration = int(duration or 0)
    if duration:
        elapsed = min(elapsed, duration)
    return max(0, elapsed), duration


def freeze_elapsed(instance: RendererInstance, now: float | None = None) -> None:
    """Freeze elapsed time at the current playback position."""
    if instance.play_start_time is None:
        return
    current_time = time.time() if now is None else now
    instance.elapsed_offset += int(current_time - instance.play_start_time)
    instance.play_start_time = None


def clear_playback(instance: RendererInstance) -> None:
    """Clear transient playback state for a renderer instance."""
    instance.play_start_time = None
    instance.elapsed_offset = 0
    instance.pending_seek = None
    instance.last_seek = None
    instance.stream_metadata = None
    instance.metadata_dirty = False
