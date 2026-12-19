# Changelog

## [1.3.2] - 2026-12-19

### Added

- DLNA controllers can now seek forward and backward within finite tracks on a single player. Seeking while paused keeps the player paused until playback resumes.

## [1.3.1] - 2026-12-14

### Added

- The provider manifest now declares its live audio-source capability and links to its issue tracker for support.
- CI now runs the official Music Assistant community-catalog checks against the 2.11 and nightly server channels.

### Changed

- Compatibility with Music Assistant 2.11: connected-player discovery, renderer source ownership, playback pause/resume, and live metadata updates now follow the 2.11 server contracts.
- Renderer audio sources now report their bound player and use the provider name, matching Music Assistant's source list.
- The provider documentation link now opens the published DLNA Receiver guide, and Music Assistant 2.11 or newer is required.
- Configuration help now uses the connected-player terminology and describes the empty-selection behavior accurately.

### Fixed

- Live track metadata and playback progress now reach Music Assistant 2.11 players during DLNA playback.
- Sender Pause and resume now control the bound output player on Music Assistant 2.11.
- Releasing a live DLNA source in Music Assistant now resets the renderer transport state and clears stale playback ownership.

## [1.3.0] - 2026-10-29

### Changed

- Player selection now uses Music Assistant's connected-player model; the previous target-player selection must be made again after upgrading.
- Each Music Assistant player now sees only the receiver source bound to that player, and display, light and source-only clients no longer receive renderers.

### Removed

- Headerless `audio/L16` is no longer advertised, because ffmpeg cannot probe that format from an unknown stream.

### Fixed

- Sender volume and mute controls now report the bound player's real state instead of a fixed default.
- A late Stop or Pause from a sender no longer affects playback owned by another source, and failed player commands return a UPnP error.
- UPnP event notifications now use the standard metadata namespaces, so namespace-aware control points process volume and transport updates.
- UPnP service descriptions are loaded once per process instead of once per renderer.

## [1.2.8] - 2026-10-13

### Fixed

- Live DLNA track metadata and playback progress now reach the owning Music Assistant player on current server versions.
- Taking over a DLNA source now stops the previous owning player, including when the audio was served through a protocol bridge.
- Sender Pause and resume now control a pause-capable output player; unsupported Pause returns a SOAP error without changing transport state.
- Provider tests now run against the installed Music Assistant package without exporting standalone test setup to upstream.

## [1.2.7] - 2026-08-12

### Changed

- Target players can now be selected directly from the available Music Assistant players.

### Fixed

- DLNA metadata containing escaped XML characters now retains its title, artist, album, artwork, and duration.
- Provider startup failures now appear through the standard Music Assistant provider error flow.
- Plugin source streaming now follows the current Music Assistant stream-details contract.
- Initial UPnP event notifications no longer delay subscription responses.

### Security

- Incoming stream URLs, redirects, and event callbacks now reject loopback and unsafe special-purpose network destinations.

## [1.2.6] - 2026-08-05

### Fixed

- Provider tests now retain valid module imports when synchronized into the Music Assistant server repository.

## [1.2.5] - 2026-08-05

### Changed

- Renderer creation and cleanup now react immediately when Music Assistant players are added or removed.

### Fixed

- Provider options are now available on loaded instances with safe defaults and legacy target-player compatibility.
- Prevented receiver renderers from being selected recursively by matching their device UUID identifiers.
- DLNA control points now receive accurate Play failures, external stop notifications, and media duration.
- Oversized or malformed DIDL metadata is rejected safely, while unexpected task and eventing errors remain visible.

## [1.2.4] - 2026-07-29

### Fixed

- Prevented DLNA renderers discovered by Music Assistant from being selected as new receiver targets and creating a recursive renderer loop.
- Playback state now returns to stopped when Music Assistant ends a cast, while the current stream remains available for a subsequent Play command.
- Unsupported seek requests now return a standards-compliant SOAP error instead of an opaque server error.
- DLNA control points now receive current playback position and duration, ordered event notifications, and standards-compliant discovery responses.
- The provider now displays a cast-audio icon in the Music Assistant interface.

### Security

- Limited active event subscriptions and their lifetime to prevent unbounded memory and notification-task growth from devices on the local network.

## [1.2.3] - 2026-07-22

### Fixed

- Empty target-player configuration now exposes all available Music Assistant players and no longer advertises an unplayable unbound renderer while no players are registered.
- DLNA `Play` now resumes paused playback without reopening the upstream stream or resetting elapsed time, and duplicate `Play` commands no longer restart an already-playing track.

## [1.2.1] - 2026-07-09

### Fixed

- Code style compliance with the stricter upstream Music Assistant lint configuration (no functional changes).

## [1.2.0] - 2026-07-09

### Changed

- Migrated to the new Music Assistant plugin sources architecture: each virtual DLNA renderer is now exposed as a first-class audio source and playback from a DLNA sender starts through the standard play flow.
- Pausing the incoming DLNA stream from the Music Assistant UI is no longer offered (matching other receiver providers); pause from the sender app instead.
- Configuration entry labels and descriptions are now localizable instead of hardcoded English text.

### Fixed

- Elapsed time and stream metadata are now tracked per renderer, so simultaneous casts to different renderers no longer corrupt each other's progress display.
- Stopping playback from the Music Assistant side now stops the renderer's progress tracking instead of leaving it running in the background.
- A renderer without an active cast now reports a clear error when playback is attempted, instead of playing silence.
- Taking over an exclusive DLNA source from another player now stops the previous player first.
- The fallback renderer (no target players configured) is startable again from the Live Inputs view.

## [1.1.8] - 2026-05-09

### Changed

- Rewrote 7 Google-style docstrings (`provider/eventing.py::EventingManager.subscribe/.renew/.notify`, `provider/provider.py::DLNAReceiverProvider._on_set_transport_uri`) to Sphinx-style `:param:` / `:returns:` / `:raises:` per the upstream music-assistant/server CLAUDE.md docstring rule.

## 0.0.1 (unreleased)

- Initial project scaffold
- UPnP MediaRenderer with AVTransport, RenderingControl, ConnectionManager
- SSDP advertisement and M-SEARCH response
- PluginProvider integration with MA streaming pipeline
- Docker and local dev environment setup
