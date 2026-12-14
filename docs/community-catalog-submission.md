# Community catalog publication

This document records the publication state of the DLNA Receiver provider in the
[Music Assistant community catalog](https://github.com/music-assistant/community-catalog)
and the steps still owned by the repository maintainer.

## Current state (2026-12-14)

- Repository: `trudenboy/ma-provider-dlna-receiver` (`dev`, Apache-2.0).
- Previous release: `v1.3.0` (2026-10-29), which predates the Music Assistant
  2.11 compatibility fixes.
- Release with fixes: `v1.3.1` (maintainer `VERSION` bump included in the
  compatibility PR; `CHANGELOG.md` entry dated 2026-12-14).
- Open pull requests: none.
- Open issues:
  - #192 "How do I install this?" (2026-11-09) — the provider is not discoverable
    in the Music Assistant UI.
  - #203 "Cannot use this from Home Assistant / Music Assistant Receiver
    (Plugin)" (2026-12-14) — the same installation gap, filed as an incident.
- Upstream documentation PR `music-assistant/music-assistant.io#626` is still
  pending; the manifest therefore points at the published project docs at
  <https://trudenboy.github.io/ma-provider-dlna-receiver/>.

## Music Assistant 2.11 compatibility fixes

The 1.3.0 release broke against the Music Assistant 2.11 player/source API:

- `PlayerController.all_players` no longer accepts `return_protocol_players`;
  internal player discovery now uses `iter_players`.
- `Player.display_name` was removed; the player name is read from `Player.name`.
- `Player.resolve_output_player()` was replaced by
  `Player.resolve_output_protocol()`; the bound output protocol is checked for
  `PlayerFeature.PAUSE` before resuming or pausing.
- `PlayerController.update_source_metadata` was replaced by
  `mass.players.audio_sources.update_metadata`; live metadata pushes use the
  source-session API.
- Live sources report their owning player through `AudioSource.owner_player_id`
  and carry the provider name without the player name.
- `PluginProvider.on_source_released` is implemented to release the stream claim
  and renderer transport state when Music Assistant lets the source go.
- The manifest declares `provides: ["audio_source"]` and `support_url`, and the
  stale connected-player strings were replaced.

## Catalog readiness

Verified locally against the official server images:

- Layout: provider lives in `provider/` (accepted folder layout).
- Domain: `dlna_receiver` is not in `reserved_domains.json` and is not a server
  provider.
- Manifest: parses with Music Assistant 2.11 (`music-assistant-models` 1.1.263),
  size within limits, `requirements` is empty.
- Icon: `provider/icon.svg` is 434 bytes and passes the catalog icon check.
- License: Apache-2.0 (recognized by GitHub).
- Catalog check-folder passed in:
  - `ghcr.io/music-assistant/server:beta` — 2.11.0rc9
  - `ghcr.io/music-assistant/server:nightly` — 2.11.0.dev2026121403
- CI now runs the reusable catalog workflow for the `2.11` and `nightly`
  channels (`.github/workflows/catalog.yml`).
- `pytest` passes (208 tests) against Music Assistant 2.11.0rc9.

## Release and submission steps (maintainer)

To publish:

1. Merge the compatibility PR into `dev`. It includes the maintainer `VERSION`
   bump to `1.3.1` and the 1.3.1 `CHANGELOG.md` entry.
2. Confirm the pipeline creates tag `v1.3.1` and a published, non-prerelease
   GitHub release. If the release was created by hand, run the **Release**
   workflow with version `1.3.1`.
3. Confirm the GitHub release `v1.3.1` is published (not draft or pre-release),
   its tag matches the version, and the release notes are the 1.3.1 changelog
   text (up to 5,000 characters) — the catalog copies the release notes for the
   Marketplace "What's new" text.
4. Confirm the **Community catalog** workflow is green on `dev`.
5. Submit the provider with the form:
   <https://github.com/music-assistant/community-catalog/issues/new?template=submit-provider.yml>

   Suggested form values:

   | Field | Value |
   |---|---|
   | Repository | `trudenboy/ma-provider-dlna-receiver` |
   | Folder | *(leave empty; the provider is in `provider/`)* |
   | Tag prefix | *(leave empty)* |
   | Moving from the server | unchecked |
   | Confirmations | both checked |

6. The submission issue runs the catalog checks on the current channels, then
   Claude reads the release against the catalog rules and a registry maintainer
   merges the admission PR. Watch the submission issue for failures or a
   reading that holds the release.

## Suggested release notes for v1.3.1

```markdown
Music Assistant 2.11 compatibility release.

- Connected-player discovery, renderer source ownership, playback pause/resume,
  and live metadata updates now follow the Music Assistant 2.11 server
  contracts.
- Renderer audio sources report their bound player and use the provider name.
- Releasing a live DLNA source resets renderer transport state and clears stale
  playback ownership.
- The manifest declares the live audio-source capability and links to working
  documentation and issue tracker.
- CI runs the official community-catalog checks for the 2.11 and nightly
  channels.
```

## Draft replies for open issues

Do not post these automatically; review and post from the maintainer account
after the release/catalog steps are in progress.

For #203:

```markdown
Thanks for reporting this. You are right: DLNA Receiver is not bundled with
Music Assistant and is not in the community catalog yet. The provider also
needed updates for Music Assistant 2.11; those fixes are prepared for the next
release and the community-catalog submission is in progress.

Once the catalog listing is live, enable the **Community catalog** in
**Settings → Marketplace**, search for **DLNA Receiver**, add it, and select
your AirPlay players under **Connected players**.
```

For #192:

```markdown
Sorry for the confusion: the provider is not bundled with Music Assistant and is
not listed in the community catalog yet, which is why it does not appear under
plugins. A Music Assistant 2.11 compatible release and catalog submission are
in progress.

When it is listed, enable the **Community catalog** in
**Settings → Marketplace**, search for **DLNA Receiver**, add the provider and
choose your connected players. Until then, the Docker and local-development
steps in the repository README can be used to run it from the repository.
```

## After admission

- The catalog checks new releases automatically; no further submission is
  needed for each version.
- Once `music-assistant/music-assistant.io#626` is merged, the manifest
  documentation URL can be switched to the upstream page
  `https://www.music-assistant.io/plugins/dlna-receiver/`.
- Close #192 and #203 once the provider is visible in the Marketplace.
