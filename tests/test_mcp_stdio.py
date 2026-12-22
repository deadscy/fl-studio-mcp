import asyncio
import json
import os
import subprocess
import sys
from datetime import timedelta

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def text_result(result):
    assert not result.isError
    return json.loads(next(item.text for item in result.content if item.type == "text"))


def test_real_stdio_initialize_list_tools_and_calls(tmp_path):
    async def run():
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "flstudio_mcp", "serve", "--simulate"],
            env={**os.environ, "FL_MCP_LOG_DIR": str(tmp_path / "logs")}, cwd=str(tmp_path))
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=10)) as s:
                init = await s.initialize()
                assert init.serverInfo.name == "FL Studio MCP"
                tools = (await s.list_tools()).tools
                render_schema = next(t for t in tools if t.name == "fl_prepare_render").inputSchema
                assert render_schema["properties"]["tail_mode"]["enum"] == ["cut", "leave", "wrap"]
                selection_schema = next(
                    t for t in tools if t.name == "fl_prepare_selection_render").inputSchema
                assert {"project_job_id", "expected_token", "selection_duration_seconds"} <= set(
                    selection_schema["required"])
                assert {t.name for t in tools} == {
                    "fl_connection_status", "fl_reconnect", "fl_disconnect",
                    "fl_capabilities", "fl_read_state", "fl_transport", "fl_set_tempo",
                    "fl_list_channels", "fl_list_mixer", "fl_list_patterns", "fl_revert_edit",
                    "fl_set_channel_volume", "fl_set_channel_pan", "fl_set_channel_mute",
                    "fl_set_mixer_volume", "fl_set_mixer_pan", "fl_set_mixer_mute",
                    "fl_piano_status", "fl_piano_prepare_read", "fl_piano_prepare_append",
                    "fl_piano_prepare_restore", "fl_piano_accept_result", "fl_piano_cancel",
                    "fl_piano_prepare_edit", "fl_piano_prepare_delete", "fl_piano_collect_result",
                    "fl_read_target", "fl_rename_target", "fl_color_target", "fl_read_solo_bank",
                    "fl_solo_target", "fl_route_channel", "fl_read_mixer_route",
                    "fl_connect_mixer_route", "fl_read_steps", "fl_write_steps",
                    "fl_select_pattern", "fl_create_pattern", "fl_clone_pattern", "fl_open_piano",
                    "fl_read_plugin", "fl_list_plugin_parameters", "fl_read_plugin_parameter",
                    "fl_set_plugin_parameter", "fl_open_plugin", "fl_read_audio_levels",
                    "fl_read_arrangement", "fl_list_playlist_tracks", "fl_set_playback_mode",
                    "fl_set_song_position", "fl_prepare_project_copy", "fl_collect_project_copy",
                    "fl_prepare_render", "fl_collect_render",
                    "fl_prepare_selection_render",
                    "fl_audio_analysis_capabilities", "fl_analyze_render",
                    "fl_song_validate_plan", "fl_song_create", "fl_song_list", "fl_song_status",
                    "fl_song_begin", "fl_song_checkpoint", "fl_song_recover"}
                status = text_result(await s.call_tool("fl_connection_status", {}))
                assert status["backend"] == "simulation" and not status["ports_open"]
                reconnect = text_result(await s.call_tool("fl_reconnect", {}))
                assert reconnect["backend"] == "simulation" and reconnect["daw_writes"] == 0
                annotations = {t.name: t.annotations for t in tools}
                assert annotations["fl_connection_status"].readOnlyHint
                assert not annotations["fl_reconnect"].idempotentHint
                disconnected = text_result(await s.call_tool("fl_disconnect", {}))
                assert disconnected["disconnected"] and disconnected["daw_writes"] == 0
                assert (await s.call_tool("fl_song_create", {"plan": {}})).isError
                assert (await s.call_tool("fl_song_status", {"workflow_id": "1" * 32})).isError
                song_plan = {
                    "label": "sdk-test", "tempo_bpm": 120.0,
                    "voices": [{"role": "keys", "channel": 0, "name": "Keys", "mixer": 0,
                                "mixer_name": "Master", "volume": 0.5}],
                    "patterns": [{"slot": 1, "name": "Keys", "bars": 4,
                                  "parts": [{"role": "keys", "notes": []}]}],
                    "sections": [{"name": p, "purpose": p, "pattern": 1}
                                 for p in ("intro", "main", "variation", "outro")]}
                planned = text_result(await s.call_tool(
                    "fl_song_validate_plan", {"plan": song_plan}))
                assert planned["valid"] and planned["bars"] == 16 and not planned["executed"]
                assert (await s.call_tool("fl_song_create", {"plan": song_plan})).isError
                assert (await s.call_tool('fl_piano_prepare_read', {
                    'target_label': 'no FL in simulation'})).isError
                assert text_result(await s.call_tool("fl_capabilities", {}))["backend"] == (
                    "simulation")
                assert text_result(await s.call_tool("fl_read_state", {}))["tempo_bpm"] == 120
                assert text_result(await s.call_tool("fl_set_tempo", {"bpm": 123.125}))[
                    "observed_bpm"] == 123.125
                assert text_result(await s.call_tool("fl_transport", {"action": "play"}))[
                    "playing"] is True
                assert text_result(await s.call_tool("fl_transport", {"action": "stop"}))[
                    "playing"] is False
                song = text_result(await s.call_tool("fl_read_arrangement", {}))
                seek = text_result(await s.call_tool("fl_set_song_position", {
                    "position_ticks": 384, "expected_token": song["token"]}))
                assert seek["state"]["position_ticks"] == 384 and seek["verified"]
                text_result(await s.call_tool("fl_revert_edit", {"edit_id": seek["edit_id"]}))
                assert (await s.call_tool("fl_prepare_project_copy", {"label": "sim"})).isError
                assert (await s.call_tool("fl_analyze_render", {"job_id": "../outside"})).isError
                plugin = text_result(await s.call_tool("fl_read_plugin", {
                    "scope": "channel", "index": 0}))
                page = text_result(await s.call_tool("fl_list_plugin_parameters", {
                    "scope": "channel", "index": 0, "expected_token": plugin["token"]}))
                assert page["total"] == 2 and page["items"][0]["name"] == "Tone"
                before_plugin = text_result(await s.call_tool("fl_read_plugin_parameter", {
                    "scope": "channel", "index": 0, "parameter": 0}))
                edit_plugin = text_result(await s.call_tool("fl_set_plugin_parameter", {
                    "scope": "channel", "index": 0, "parameter": 0, "value": 0.625,
                    "expected_token": before_plugin["token"]}))
                assert edit_plugin["verified"] and edit_plugin["state"]["value"] == 0.625
                text_result(await s.call_tool("fl_revert_edit", {
                    "edit_id": edit_plugin["edit_id"]}))
                restored_plugin = text_result(await s.call_tool("fl_read_plugin_parameter", {
                    "scope": "channel", "index": 0, "parameter": 0}))
                assert restored_plugin["state"] == before_plugin["state"]
                before = text_result(await s.call_tool("fl_read_target", {
                    "scope": "channel", "index": 0}))
                changed = text_result(await s.call_tool("fl_rename_target", {
                    "scope": "channel", "index": 0, "name": "D MCP thử",
                    "expected_token": before["token"]}))
                assert changed["verified"] and changed["state"]["name"] == "D MCP thử"
                text_result(await s.call_tool("fl_revert_edit", {"edit_id": changed["edit_id"]}))
                assert text_result(await s.call_tool("fl_read_target", {
                    "scope": "channel", "index": 0}))["state"] == before["state"]
                assert (await s.call_tool("fl_color_target", {
                    "scope": "channel", "index": 0, "rgb": True,
                    "expected_token": before["token"]})).isError
                for name in ("fl_list_channels", "fl_list_mixer", "fl_list_patterns"):
                    page = text_result(await s.call_tool(name, {"start": 0, "limit": 1}))
                    assert page["returned"] == 1
                    assert page["backend"] == "simulation"
                assert text_result(await s.call_tool("fl_list_patterns", {}))[
                    "items"][0]["index"] == 1
                for scope, index, name in [("channel", 0, "Simulated channel"),
                                            ("mixer", 1, "Insert 1")]:
                    for control, before, after in [("volume", 0.8, 0.4375),
                                                   ("pan", 0.0, -0.375), ("mute", False, True)]:
                        edited = text_result(await s.call_tool(f"fl_set_{scope}_{control}", {
                            "index": index, "value": after, "expected_name": name,
                            "expected_value": before}))
                        assert edited["observed_value"] == after
                        restored = text_result(await s.call_tool("fl_revert_edit", {
                            "edit_id": edited["edit_id"]}))
                        assert restored["observed_value"] == before
                for name, args in [
                    ("fl_set_tempo", {"bpm": 600}), ("fl_set_tempo", {"bpm": "120"}),
                    ("fl_set_tempo", {"bpm": True}),
                    ("fl_transport", {"action": "record"}), ("unknown", {}),
                    ("fl_list_channels", {"start": -1}),
                    ("fl_list_mixer", {"limit": 17}),
                    ("fl_list_patterns", {"start": True}),
                    ("fl_set_channel_mute", {"index": 0, "value": 1,
                        "expected_name": "Simulated channel", "expected_value": False}),
                    ("fl_set_mixer_volume", {"index": True, "value": 0.5,
                        "expected_name": "Master", "expected_value": 0.8})]:
                    assert (await s.call_tool(name, args)).isError
    asyncio.run(run())


def test_real_mode_port_error_is_mcp_error_not_fake_success(tmp_path):
    async def run():
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "flstudio_mcp", "serve"],
            env={**os.environ, "FL_MCP_LOG_DIR": str(tmp_path),
                 "FL_MCP_REQUEST_PORT": "MISSING-PHASE-A-TEST-REQUESTS",
                 "FL_MCP_RESPONSE_PORT": "MISSING-PHASE-A-TEST-RESPONSES"})
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=10)) as s:
                await s.initialize()
                result = await s.call_tool("fl_read_state", {})
                assert result.isError
                assert "port_missing" in result.content[0].text
    asyncio.run(run())


def test_startup_errors_never_pollute_protocol_stdout(tmp_path):
    result = subprocess.run([sys.executable, "-m", "flstudio_mcp", "serve"],
                            env={**os.environ, "FL_MCP_TIMEOUT": "bad"},
                            capture_output=True, timeout=15)
    assert result.returncode == 2
    assert result.stdout == b""
    assert b"setup_error" in result.stderr


def test_generated_config_uses_absolute_executable_and_real_backend():
    from pathlib import Path
    result = subprocess.run([sys.executable, "-m", "flstudio_mcp", "config"],
                            capture_output=True, timeout=15, check=True)
    entry = json.loads(result.stdout)["mcpServers"]["flstudio-phase-a"]
    assert Path(entry["command"]).is_absolute()
    assert Path(entry["command"]).exists()
    assert entry["args"] == ["-m", "flstudio_mcp", "serve"]
    assert "FL_MCP_REQUEST_PORT" in entry["env"]
    assert "FL_MCP_RESPONSE_PORT" in entry["env"]


def test_explicit_audio_engine_config_roundtrip(tmp_path, monkeypatch):
    from flstudio_mcp.config import Config

    engine = str(tmp_path / "custom ffmpeg.exe")
    monkeypatch.setenv("FL_MCP_FFMPEG", engine)
    result = subprocess.run(
        [sys.executable, "-m", "flstudio_mcp", "config"], capture_output=True,
        timeout=15, check=True,
    )
    entry = json.loads(result.stdout)["mcpServers"]["flstudio-phase-a"]
    assert entry["env"]["FL_MCP_FFMPEG"] == engine
    assert str(Config.from_env().ffmpeg_path) == engine
