"""Exercise renderer seeks through the provider and real MA source sessions."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncGenerator
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, cast

import pytest
from music_assistant_models.enums import MediaType, QueueOption
from music_assistant_models.errors import AudioError

from music_assistant.controllers.players.audio_source_sessions import AudioSourceSessions
from provider.constants import (
    TRANSPORT_STATE_PAUSED,
    TRANSPORT_STATE_PLAYING,
    TRANSPORT_STATE_STOPPED,
)
from provider.metadata import position_for
from provider.provider import DLNAReceiverProvider

from .test_provider import (
    _make_contract_provider,
    _make_instance,
    _mass_stub,
    _StreamResponse,
    _StreamSession,
)

if TYPE_CHECKING:
    from provider.models import RendererInstance

PLAYER = "office"
URL = "http://192.0.2.10/track.flac"
DIDL = '<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/"><item><res duration="00:01:30"/></item></DIDL-Lite>'


@pytest.fixture
def receiver() -> tuple[DLNAReceiverProvider, RendererInstance]:
    """Provide one loaded track, with no output selected yet."""
    inst = _make_instance(PLAYER, "Office", URL)
    inst.current_metadata = {"duration": "00:01:30"}
    provider = _make_contract_provider(DLNAReceiverProvider, {PLAYER: inst})
    player = SimpleNamespace(available=True, synced_to=None, active_group=None, group_members=[])
    players = SimpleNamespace(
        get_player=lambda _, **_kw: player, trigger_player_update=lambda _: None
    )
    processing = SimpleNamespace(clear_source=lambda *_args, **_kwargs: None)
    mass = _mass_stub(players=players, streams=SimpleNamespace(audio_processing=processing))
    players.audio_sources = AudioSourceSessions(cast("Any", mass))
    provider.mass = cast("Any", mass)
    return provider, inst


async def test_seek_before_play_is_silent_and_cleared_on_stop_or_uri_change(
    receiver: tuple[DLNAReceiverProvider, RendererInstance],
) -> None:
    """Position the next Play without starting or stopping a different source."""
    provider, inst = receiver
    assert await provider._on_seek(inst, 20)
    assert position_for(inst) == (20, 90)
    assert await provider._on_stop(inst)
    assert position_for(inst) == (0, 90)
    assert await provider._on_seek(inst, 33)
    await provider._on_set_transport_uri(inst, URL + "?new", DIDL)
    assert inst.pending_seek is None
    assert position_for(inst) == (0, 90)


async def test_seek_does_not_transfer_ownership_or_cross_players(
    receiver: tuple[DLNAReceiverProvider, RendererInstance],
) -> None:
    """Reject live media, groups, missing claims and invalid positions."""
    provider, inst = receiver
    assert not await provider._on_seek(inst, -1)
    assert not await provider._on_seek(inst, 90)
    await provider._on_set_transport_uri(inst, URL + ".m3u8", DIDL)
    assert not await provider._on_seek(inst, 4)
    await provider._on_set_transport_uri(inst, URL, DIDL)
    player = cast("Any", provider.mass.players.get_player(PLAYER))
    player.synced_to = "another"
    assert not await provider._on_seek(inst, 4)
    player.synced_to = None
    player.active_group = "group"
    assert not await provider._on_seek(inst, 4)
    player.active_group = None
    inst.renderer.transport_state = TRANSPORT_STATE_PLAYING
    assert not await provider._on_seek(inst, 4)
    provider._claims[PLAYER] = ("another", "foreign")
    assert not await provider._on_seek(inst, 4)
    assert position_for(inst) == (0, 90)


async def _start_session(provider: DLNAReceiverProvider, stream_id: str) -> None:
    players = provider.mass.players
    source = (await provider.get_audio_sources())[0]
    session = players.audio_sources.start(PLAYER, source, provider.instance_id)
    await provider.on_source_selected(PLAYER, PLAYER, PLAYER, stream_id)
    assert players.audio_sources.claim(session, session.playback_session_id, stream_id)


@pytest.fixture
async def playing(
    receiver: tuple[DLNAReceiverProvider, RendererInstance], monkeypatch: pytest.MonkeyPatch
) -> AsyncGenerator[tuple[DLNAReceiverProvider, RendererInstance, list[bytes]]]:
    """Run selections through MA sessions and capture what the new consumer reads."""
    provider, inst = receiver
    mass = cast("Any", provider.mass)
    sessions = mass.players.audio_sources
    delivered: list[bytes] = []

    async def release(player: str, **expected: str) -> None:
        session = sessions.get(player)
        assert session is not None
        assert expected == {
            "source_id": PLAYER,
            "playback_session_id": session.playback_session_id,
            "provider_instance_id": provider.instance_id,
        }
        sessions.end(player)
        await provider.on_source_released(PLAYER, player)

    async def play(player: str, uri: str, option: QueueOption) -> None:
        assert player == PLAYER
        assert option == QueueOption.PLAY
        assert uri == f"{provider.instance_id}://audio_source/{PLAYER}"
        await _start_session(provider, f"stream-{len(delivered)}")
        details = await provider.get_stream_details(PLAYER, MediaType.AUDIO_SOURCE)
        sessions.get(player).attach_streamdetails(details)
        stream = provider.get_audio_stream(details)
        delivered.append(b"".join([part async for part in stream]))

    async def decoded(source: AsyncGenerator[bytes], seconds: int) -> AsyncGenerator[bytes]:
        async for chunk in source:
            yield chunk[seconds:]
            yield b"tail"

    mass.http_session = _StreamSession([_StreamResponse(200, chunks=(b"abcd",)) for _ in range(3)])
    monkeypatch.setattr("provider.provider.audio_at", decoded)
    mass.players.deselect_source = release
    mass.player_queues = SimpleNamespace(play_media=play)
    await _start_session(provider, "original")
    inst.renderer.transport_state = TRANSPORT_STATE_PLAYING
    try:
        yield provider, inst, delivered
    finally:
        await provider.unload()


async def test_playing_seek_replaces_stream_and_updates_clock_once(
    playing: tuple[DLNAReceiverProvider, RendererInstance, list[bytes]],
) -> None:
    """Forward and backward requests deliver the appropriate bytes to the new session."""
    provider, inst, delivered = playing
    assert await provider._on_seek(inst, 2)
    assert await provider._on_seek(inst, 2)
    assert delivered == [b"cdtail"]
    assert await provider._on_seek(inst, 1)
    assert delivered == [b"cdtail", b"bcdtail"]
    session = provider.mass.players.audio_sources.get(PLAYER)
    assert session is not None
    assert session.stream_metadata is not None
    assert session.stream_metadata.elapsed_time == 1
    assert session.stream_metadata.uri == f"{provider.instance_id}://audio_source/{PLAYER}"
    assert position_for(inst, inst.play_start_time) == (1, 90)


async def test_paused_seek_waits_for_resume(
    playing: tuple[DLNAReceiverProvider, RendererInstance, list[bytes]],
) -> None:
    """A paused renderer must not start until the sender asks it to."""
    provider, inst, delivered = playing
    inst.renderer.transport_state = TRANSPORT_STATE_PAUSED
    assert await provider._on_seek(inst, 3)
    assert not delivered
    assert inst.play_start_time is None
    assert position_for(inst) == (3, 90)
    assert await provider._on_play(inst, TRANSPORT_STATE_PAUSED)
    assert delivered == [b"dtail"]
    assert inst.pending_seek is None


async def test_seek_aborts_on_handoff_during_decode(
    playing: tuple[DLNAReceiverProvider, RendererInstance, list[bytes]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A slow decode must not evict a newer claim, even on the same player."""
    provider, inst, delivered = playing
    closed = asyncio.Event()

    async def replace_claim(_source: AsyncGenerator[bytes], _seconds: int) -> AsyncGenerator[bytes]:
        await _start_session(provider, "replacement")
        try:
            yield b"stale"
        finally:
            closed.set()

    monkeypatch.setattr("provider.provider.audio_at", replace_claim)
    assert not await provider._on_seek(inst, 3)
    assert closed.is_set()
    assert not delivered
    assert provider._claims[PLAYER] == (PLAYER, "replacement")
    assert position_for(inst) == (0, 90)


async def test_rejected_seek_after_release_has_no_stale_clock(
    playing: tuple[DLNAReceiverProvider, RendererInstance, list[bytes]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Refusing the replacement after release leaves the renderer stopped."""
    provider, inst, delivered = playing

    async def reject(*_args: object, **_kwargs: object) -> None:
        raise AudioError("Output busy")

    monkeypatch.setattr(provider.mass.player_queues, "play_media", reject)
    assert not await provider._on_seek(inst, 1)
    assert not delivered
    assert inst.renderer.transport_state == TRANSPORT_STATE_STOPPED
    assert not provider._seeks
    assert inst.last_seek is None


async def test_seek_cancellation_closes_decoder_before_release(
    playing: tuple[DLNAReceiverProvider, RendererInstance, list[bytes]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Cancellation during prebuffering leaves the original stream intact."""
    provider, inst, delivered = playing
    ready = asyncio.Event()
    closed = asyncio.Event()

    async def blocked(_source: AsyncGenerator[bytes], _seconds: int) -> AsyncGenerator[bytes]:
        try:
            ready.set()
            await asyncio.Event().wait()
            yield b"never"
        finally:
            closed.set()

    monkeypatch.setattr("provider.provider.audio_at", blocked)
    task = asyncio.create_task(provider._on_seek(inst, 1))
    await asyncio.wait_for(ready.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert closed.is_set()
    assert not delivered
    assert provider._claims[PLAYER] == (PLAYER, "original")


async def test_unclaimed_replacement_is_released_on_timeout(
    playing: tuple[DLNAReceiverProvider, RendererInstance, list[bytes]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A player that never fetches its new stream must not start it after the fault."""
    provider, inst, delivered = playing
    players = provider.mass.players

    async def select_only(*_args: object, **_kwargs: object) -> None:
        source = (await provider.get_audio_sources())[0]
        players.audio_sources.start(PLAYER, source, provider.instance_id)

    monkeypatch.setattr(provider.mass.player_queues, "play_media", select_only)
    monkeypatch.setattr("provider.provider._HANDOFF_TIMEOUT", 0.01)
    assert not await provider._on_seek(inst, 2)
    assert players.audio_sources.get(PLAYER) is None
    assert not delivered
    assert not provider._seeks


async def test_group_change_during_deselection_prevents_replay(
    playing: tuple[DLNAReceiverProvider, RendererInstance, list[bytes]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Recheck the output after waiting for a slow release."""
    provider, inst, delivered = playing
    players = provider.mass.players
    release = players.deselect_source

    async def join_group(player_id: str, **kwargs: Any) -> None:
        await release(player_id, **kwargs)
        cast("Any", players.get_player(player_id)).active_group = "another"

    monkeypatch.setattr(players, "deselect_source", join_group)
    assert not await provider._on_seek(inst, 2)
    assert not delivered


async def test_stale_stream_cannot_take_the_prepared_audio(
    playing: tuple[DLNAReceiverProvider, RendererInstance, list[bytes]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A reconnected consumer with the old StreamDetails must not take the first chunk."""
    provider, inst, delivered = playing
    players = provider.mass.players
    details = await provider.get_stream_details(PLAYER, MediaType.AUDIO_SOURCE)
    session = players.audio_sources.get(PLAYER)
    assert session is not None
    session.attach_streamdetails(details)
    release = players.deselect_source

    async def reconnect(player_id: str, **kwargs: Any) -> None:
        await provider.on_source_selected(PLAYER, PLAYER, PLAYER, "reconnected")
        assert players.audio_sources.claim(session, session.playback_session_id, "reconnected")
        with pytest.raises(AudioError):
            await anext(provider.get_audio_stream(details))
        await release(player_id, **kwargs)

    monkeypatch.setattr(players, "deselect_source", reconnect)
    assert not await provider._on_seek(inst, 2)
    assert not delivered


async def test_fetch_failure_keeps_old_session(
    playing: tuple[DLNAReceiverProvider, RendererInstance, list[bytes]],
) -> None:
    """HTTP failure before the first decoded byte must leave the current track alone."""
    provider, inst, delivered = playing
    cast("Any", provider.mass).http_session = _StreamSession([_StreamResponse(404)])
    session = provider.mass.players.audio_sources.get(PLAYER)
    inst.elapsed_offset = 35
    assert not await provider._on_seek(inst, 2)
    assert provider.mass.players.audio_sources.get(PLAYER) is session
    assert position_for(inst) == (35, 90)
    assert inst.renderer.transport_state == TRANSPORT_STATE_PLAYING
    assert not delivered


async def test_cancelled_reselection_does_not_leave_unclaimed_source(
    playing: tuple[DLNAReceiverProvider, RendererInstance, list[bytes]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Clean up a cancelled play request even when it never reached the player."""
    provider, inst, delivered = playing
    selected = asyncio.Event()
    sessions = provider.mass.players.audio_sources

    async def block_after_selection(*_args: object, **_kwargs: object) -> None:
        source = (await provider.get_audio_sources())[0]
        sessions.start(PLAYER, source, provider.instance_id)
        selected.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(provider.mass.player_queues, "play_media", block_after_selection)
    task = asyncio.create_task(provider._on_seek(inst, 2))
    await asyncio.wait_for(selected.wait(), 2)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert sessions.get(PLAYER) is None
    assert not provider._seeks
    assert not delivered


async def test_releasing_previous_track_preserves_pending_position(
    playing: tuple[DLNAReceiverProvider, RendererInstance, list[bytes]],
) -> None:
    """A late teardown of the previous track must not rewind the new URI."""
    provider, inst, delivered = playing
    await provider._on_set_transport_uri(inst, URL + "?next", DIDL)
    inst.renderer.transport_state = TRANSPORT_STATE_STOPPED
    assert await provider._on_seek(inst, 12)
    await provider.on_source_unselected(PLAYER, PLAYER, "original")
    assert position_for(inst) == (12, 90)
    assert inst.pending_seek == 12
    assert not delivered
