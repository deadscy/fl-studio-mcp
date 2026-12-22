# Local MIDI protocol v1

`F0 7D 46 4C 4D 43 50 01 <ASCII JSON> F7`

`7D` is the non-commercial development manufacturer ID; `FLMCP` namespaces this
local protocol. Maximum complete frame size: 4096 bytes. JSON uses ASCII escaping
for Unicode, so every payload byte is MIDI-safe. Duplicate keys and NaN/Infinity
are rejected. Malformed frames have no execution and no response.

Request fields are exact:

```json
{"kind":"request","id":"0123456789abcdef0123456789abcdef","op":"state","args":{},"expires_at":1792670003.0}
```

The timestamp example is illustrative: callers must generate a fresh epoch deadline.
Both ends run on one machine. Valid deadlines must be in the future and at most
15 seconds ahead. The external client allows timeouts of 0.1–10 seconds.

Operations: `capabilities`, `state`, `play`, `stop`, `set_tempo`, `list_channels`,
`list_mixer`, `list_patterns`. `set_tempo` accepts exactly
`{"bpm": <finite number 10..522>}`. Booleans are not BPM.
List operations accept exactly `{"start": <integer >=0>, "limit": <integer 1..16>}`.
Booleans/strings are not valid page integers.

C1 adds `set_channel_volume`, `set_channel_pan`, `set_channel_mute`,
`set_mixer_volume`, `set_mixer_pan`, `set_mixer_mute`. Exact arguments:
`{"index":0,"value":0.5,"expected_name":"...","expected_value":0.75}`.
Index is a non-negative integer, volume 0..1 and pan -1..1 are finite numbers,
mute requires booleans for both value fields. Numeric comparisons tolerate 1e-5.
Channels always use global indexes, mixer includes Master(0) and actual inserts.

`revert_edit` accepts exactly `{"edit_id":"<receipt from successful changed edit>"}`.
Receipts store before/after, target name/count and the original bounded operation.
They are volatile, capped at 32, and cleared on project load/controller reload.
Restores compare current name/count/value and use the same stopped/record-off guard.
Successful restores consume the old receipt and return a new one for the restore.

Only one write may await verification. If immediate read-back differs, production
defers the response and checks read-only in OnIdle for at most 750 ms or the request
deadline, whichever is earlier. The setter is called once. Pending duplicate IDs
are coalesced; conflicting/malformed reuse cannot replace the original response.
Reads still work; other writes return busy. Project load cancels pending verification.
An unconfirmed write returns verification_failed, never a false verified success.

List responses are capped at 1024 bytes including the complete envelope, a conservative
budget tested on this Windows/FL path. Follow `next_start`, even when fewer items than
requested were returned. No names are truncated. An item/metadata too large for one
page returns `response_too_large`. Counts are live and can change between requests;
pagination is not a transactionally frozen project snapshot.

For A–E lists, `start` is a zero-based offset. Channel indexes are global zero-based (API >=33).
Mixer indexes include Master(0) plus actual inserts (API >=38), excluding utility tracks;
counts are refreshed after users add inserts. Pattern item indexes are one-based and may
be sparse. For example, slots 1/3/7 have ordinal page offsets 0/1/2. API >=23 is required:
scan 1..patternMax() and omit isPatternDefault() slots. Renamed/colored empty slots are
included. Metadata includes current slot index/name even when the pattern bank is empty.

Success: `{"kind":"response","id":"...","ok":true,"result":{...}}`.
Failure: `{"kind":"response","id":"...","ok":false,"error":{"code":"...","message":"..."}}`.

Error codes include `invalid_request`, `expired`, `unsupported`, `busy`, `recording`,
`id_collision`, `fl_api_error`, `invalid_state`, `response_too_large`.
Control errors also include `invalid_index`, `conflict`, `playing`,
`verification_failed`, `edit_not_found`, `project_changed`.
Client errors include `port_missing`, `bridge_in_use`,
`timeout`, `midi_io_error`, `invalid_response`.

The controller retains 64 request IDs/results. A duplicate valid request receives
the cached result; changing content under an existing ID is rejected. Expired
requests are rejected even if previously cached. Cache is volatile, not a durable
exactly-once guarantee. The server does not automatically retry writes. After a
timeout, an operation may already have executed; read state before deciding to retry.

One thread/process at a time owns each response port, using a file lock under
`%LOCALAPPDATA%\FLStudioMCPPhaseA`. No implicit default MIDI-device selection.
Replies must match the current UUID and response kind; foreign traffic is ignored.
Looped responses cannot generate more responses. Use two dedicated virtual cables.

FL control API calls happen in `OnSysEx` and `OnIdle`, on FL's callback thread. There are no FL
worker threads, polling filesystem jobs, `eval`, `exec` or arbitrary API dispatch.
Logs contain operation IDs/status/timing, not project contents. This is local IPC
for one trusted Windows session; MIDI UUIDs correlate replies and are not authentication.

## Piano Roll C3 is a separate workflow with UI execution

Server0.9.0/controller0.8.0 retain protocol1. None of the nine `fl_piano_*`
tools is a SysEx operation. The server generates a bounded `.pyscript`; the user/
computer-use agent runs it in the intended Piano Roll. File mode uses one owned,
precreated JSON file in the script directory and a UUID claim before any score write.
`fl_piano_collect_result` reads that fixed path (1 MiB cap); no background file
polling or automatic UI launcher is exposed. The file channel must pass a live
read/collect handshake before writes. Score limit is 512, versus 8 in dialog mode.
Dialog fallback still transcribes observed JSON into `fl_piano_accept_result`.

All writes require a separate post-commit read job with a new UUID before a receipt
can be issued. During this step collect/accept returns `awaiting_verification`,
not success. File evidence is `fl_file`, fallback is `assisted_ui`; both retain
`target_machine_verified=false`. Prepare returns `executed=false`. No arbitrary
Python/API/path input is accepted. See [PIANO_ROLL.md](PIANO_ROLL.md) for schema,
expiry, guards, replay/unknown outcomes, cancellation and local receipts.

## Stage D controller workflow

Four new reads and ten writes share protocol 1. The installer embeds
`workflow_runtime.py` into `controller.py`, removing the single relative import;
the installed script has no external Python package dependency. API capability
negotiation includes every D operation, while the total reply stays within the
verified 1024-byte MIDI budget. Oversized replies return `response_too_large`.

D snapshot tokens hash canonical JSON, session and project-load epoch. Tokens
correlate guarded state; they do not authenticate senders or prove stable target
identity. Writes preflight their conservative reply size, apply once, and use
the same deferred OnIdle verification as C1. No receipt exists for an unconfirmed
write. Steps protect boolean grid windows; solo protects bank mute/solo state;
routing guards topology and the selected edge. Clone reports only native request
and destination metadata, not full content verification. `open_piano` calls public
FL UI APIs, never injects OS keys or executes a `.pyscript` automatically.
See [WORKFLOW.md](WORKFLOW.md) for exact bounds and restore limitations.

## Stage E plugin extension

Six tools add seven internal operations: `plugin_caps`, `read_plugin`,
`list_plugin_params`, `read_plugin_param`, `set_plugin_param`, `open_plugin`,
`read_audio_levels`. Protocol stays1. Core `capabilities` adds only the
`plugin_caps=true` flag and stays within1024 bytes (live encoded reply1004).
The MCP `fl_capabilities` tool then requests `plugin_caps` and merges operations
and `plugin_policy` on the server. These two requests are not an atomic host snapshot;
each operation still checks its own live capability. Old controllers keep working
without the extension flag; no simulation fallback is used for missing APIs.

Installer embeds both `workflow_runtime.py` and `plugin_runtime.py`; the FL script
requires no external package. Plugin writes preflight reply size, call setter once,
verify identity/value on OnIdle and use the shared bounded receipt cache. Tokens
bind metadata/load epoch and, for parameter reads, the selected value; metadata
cannot prove same-type instance replacement or hidden preset state. Oversized
parameter pages use `next_start`; display strings are optional and excluded from
tokens. `open_plugin` only requests native editor focus. Peak replies contain
raw mixer meter snapshots with `audio_capture=false`. Full schemas and limits:
[PLUGINS.md](PLUGINS.md).

Finite host parameter values outside0..1 remain observable as `value=null`,
`raw_value`, `writable=false`, `reason=host_value_outside_0_1`; the normalized
setter rejects these targets before applying anything. Non-finite values remain
errors. This handles legacy preset values without clamping or aborting every page.

## Stage F song extension and assisted artifacts

F adds five internal MIDI operations: `arrangement_caps`, `read_arrangement`,
`list_playlist_tracks`, `set_playback_mode`, `set_song_position`. Protocol stays1.
Discovery follows core `capabilities` → `plugin_caps` → `arrangement_caps`;
the server merges operation maps and `arrangement_policy`. These three sequential
reads are not atomic. Core frame remains1004 bytes on the tested host. Missing
extension flags preserve old-controller behavior; actual calls still gate APIs.
Installer embeds workflow, plugin and arrangement runtimes into one standalone
controller file. There is no external package dependency inside FL.

Exact argument objects: reads/caps `{}`, Playlist `{"start":1,"limit":8}`,
mode `{"mode":"song","expected_token":"<64 lowercase hex>"}`, seek
`{"position_ticks":96,"expected_token":"<64 lowercase hex>"}`. Extra fields
and booleans as integers are rejected. Playlist start uses native1..128, not the
ordinal offset of earlier lists; limit1..16. Response total=null and
clips_available=false; next_start terminates at the pilot bound, not host count.
Position is integer0..2147483647 within song length and Song mode. Reads retain
native length/selection units and title metadata; title is not a file path.

F writes use fresh state/load-epoch tokens, stopped/Record-off/safeToEdit guards,
preflight reply budget, apply once and deferred OnIdle read-back. Explicit mode
avoids native toggle on no-op. Shared receipts restore only the changed field,
not an arrangement transaction or mode plus playhead together. No clip identity
or native undo is implied. See [ARRANGEMENT.md](ARRANGEMENT.md).

Four artifact MCP tools are server-side jobs, not SysEx operations. Prepare
reserves a UUID folder and returns executed=false plus Save As/export UI steps;
collect reads only its fixed file, capped512MiB, with SHA256 stability checks.
TTL3600s, max128 jobs/root and a process file lock; expiry retains output files.
No arbitrary path/API input, background render trigger or UI injection exists.
FLP collection fingerprints bytes without interpreting format/content. WAV
collection accepts bounded integer PCM16/24/32 mono/stereo and reports numeric
checks; it cannot machine-verify the active source project, listening quality,
true peak or loudness. Failed numeric checks keep evidence for review.

## G1 server-side journals (server0.9.0, controller0.8.0)

No new SysEx operations or controller update. Seven `fl_song_*` MCP tools validate
bounded composition plans and maintain local journals. Begin persists a pending
attempt before separate tools/UI work; checkpoint uses allowlisted reads and
owned Piano/artifact records, never dispatches DAW writes. Revision guards and
atomic file replacement serialize journal transitions. Checksums/history detect
accidental corruption, not malicious authenticated tampering. List/status recover
IDs after lost replies; recover observes or abandons without replay/undo/delete.
Pending external outcome stays unknown until appropriate evidence is checked.
Snapshot labels bind workflow/attempt/pattern/role but cannot prove target identity.
Listening is a separate operator attestation, pending until passed. Limits and
schemas: [SONG_WORKFLOW.md](SONG_WORKFLOW.md).

## G2 server-side analysis (server0.10.0, controller0.8.0)

No native operation or SysEx change. Two MCP tools probe a local FFmpeg engine
and measure only loudnorm input statistics of an owned collected integer PCM WAV.
No arbitrary paths, filters, subprocess command or normalization through MCP.
Reports bind WAV/source/engine hashes and live separately from old job/journal data.
Expired collected jobs may be analyzed after hash checks; preparation/collection TTL
remains3600s. A new workflow review may attach a matching report without asserting
listening or mastering approval. Whole-song render adds cut/leave expectations,
but export settings still require UI observation. F/G1 manifests default to cut.
Limits, configuration and semantics: [AUDIO_QUALITY.md](AUDIO_QUALITY.md).

## H1 recovery (server0.13.0, controller0.8.0)

H2/server0.14.0 adds `fl_disconnect` (64 MCP tools). This is server-local:
close its handles and release its own lease, zero DAW writes, no new native
opcode. Keep process diagnostics including unknown writes. A subsequent request
may open ports again; suspend other calls during operator FileExit. Controller
bytes, bridge0.8.0/protocol1 and old durable schemas remain unchanged.

H1/server0.13.0 adds `fl_connection_status` and `fl_reconnect` on the MCP side
(63 tools total at H1). Neither adds a native opcode. Status sends no MIDI; reconnect
releases this client's handles/lease then reads capabilities/state without replay.
Timeout/malformed response/I/O release handles; unknown-write diagnostics remain
in this process across later reads/reconnect, bounded to16 entries plus total.
Generic conflict may be detected after a setter and is conservatively unknown.
Metadata commits now flush/fsync before atomic replace. Existing journal/schema
and controller0.8.0/protocol1 remain compatible. Recovery, Windows mapping and
durability limits: [RELIABILITY.md](RELIABILITY.md).

## G4 compatibility clients (server0.12.0, controller0.8.0)

G4/server0.12.0 giữ nguyên61tools và wire protocol/controller0.8.0. Các probe
compatibility theo khoảng và explicit parameter roundtrip là script client dùng
tools hiện có, không thêm MIDI opcode hoặc tự trigger UI. Giới hạn theo phiên bản/
parameter/PPQ/tempo fixture: [COMPATIBILITY.md](COMPATIBILITY.md).

## G3 assisted render scopes (server0.11.0, controller0.8.0)

No new native operation. The selection prepare tool uses an unchanged arrangement
token plus a positive raw selection and operator-expected duration. It never derives
seconds from current tempo or assumes raw units across hosts/PPQ. New manifests
record render_scope/duration_source/selection_raw; old manifests default to whole
song. Wrap uses the same duration tolerance as cut, without a loop quality claim.
Song journal render checkpoints reject selection scope. The compatibility probe
uses existing read tools only, bounded pagination and metadata read-back; it does
not establish parameter-write/render support. See [RENDER_PROFILES.md](RENDER_PROFILES.md).
