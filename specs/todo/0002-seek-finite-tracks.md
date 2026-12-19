---
id: "0002"
title: "Seek within tracks sent by a DLNA control point"
size: L
status: todo
priority: P1
effort_minutes: 120
---

## Problem Statement

Dragging the timeline in a controller has no effect. The receiver returns UPnP
error 710 even for a single file with a known duration. Changing just the
reported position would leave the listener hearing the old part of the track.

## Solution Summary

Accept REL_TIME and ABS_TIME on a single finite track. For a playing track,
reopen the source through the existing HTTP proxy, discard decoded audio up
to the requested second with Music Assistant's FFmpeg helper, then hand off
the resulting stream to a fresh session on the same player. The control point
still owns the playlist. Do not add a public stream endpoint or change
the player's native seeking capabilities.

## Acceptance Criteria

1. A sender can discover Seek and query current transport actions. Both time
   units refer to the start of the single track.
2. Paused and stopped seeks update the pending position without starting audio.
   A new URI or Stop clears the pending position.
3. Seeking a live broadcast, an unknown duration, a group or a source owned by
   another player is rejected. A bad target never replaces the active stream.
4. A playing seek advances or rewinds audio and reports its new position
   only after the replacement stream is accepted. A duplicate request does
   not restart playback a second time.
5. A failed fetch, expired URL or ownership change during preparation cannot
   stop another session. Close unconsumed audio on failure or cancellation.
6. The same outbound URL and redirect checks apply on every open. FFmpeg
   receives a pipe, never the sender's URL. Decoded audio stays in memory.

## Test Plan

- Exercise SOAP actions, faults, position reporting and service descriptions.
- Exercise the provider with tracked stream consumers, including failed
  preparation, competing claims and teardown.
- Use an audio fixture with distinguishable intervals to check the decoded
  offset. On an idle renderer, use a silent file to verify forward and
  backward changes followed by normal progress.

## Sequence Diagram

```mermaid
sequenceDiagram
    participant C as Controller
    participant R as Receiver
    participant A as Audio source
    participant M as Music Assistant
    C->>R: Seek(time)
    R->>R: Validate track, time and ownership
    alt Paused or stopped
        R->>R: Remember position for Play
    else Playing
        R->>A: Prepare audio from requested time
        A-->>R: First decoded chunk
        R->>M: Release matching session and play source
        M->>A: Claim and consume replacement
        A-->>R: Confirm new session
        R->>R: Update elapsed time
    end
    R-->>C: Success or SOAP fault
```

## Data Model

Each renderer has a pending offset and the most recent successful seek for
short-term duplicate suppression. An in-flight replacement holds the decoded
iterator and its first chunk until consumed. None of this state is persisted.
No settings, shared API models or database migrations are involved.
