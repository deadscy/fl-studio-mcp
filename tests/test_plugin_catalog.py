import asyncio
import json
import os
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from flstudio_mcp.plugin_catalog import PluginCatalog


def preset(root, relative, metadata=None, encoding="utf-8"):
    file = root / relative
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_bytes(b"Opaque FL preset fixture")
    if metadata:
        file.with_suffix(".nfo").write_text(metadata, encoding=encoding)
    return file


XFER = "ps_name=Serum 2\nps_files=1\nps_file_vendorname_0=Xfer Records\n"


def test_favorites_and_installed_have_separate_paths_and_kind_filters(tmp_path):
    favorite = preset(tmp_path, "Generators/Instrument/Serum 2.fst")
    installed = preset(tmp_path, "Installed/Generators/VST3/Serum 2.fst", XFER, "utf-16")
    effect = preset(tmp_path, "Installed/Effects/VST3/Serum 2 FX.fst")
    preset(tmp_path, "Unrelated/Serum 2.fst", XFER)
    catalog = PluginCatalog(tmp_path)
    page = catalog.search("sErUm 2", kind="generator", limit=1)
    assert page["total"] == 2 and page["next_start"] == 1
    match = page["items"][0]
    assert match["preset_path"] == str(favorite)
    assert match["vendor"] == "Xfer Records" and match["format"] == "VST3"
    assert match["metadata_source"] == "installed_name_match"
    second = catalog.search("serum 2", kind="generator", start=1, limit=1)
    assert second["items"][0]["preset_path"] == str(installed) and second["next_start"] is None
    assert catalog.search("xfer vst3", group="Instrument", source="favorite")["total"] == 1
    assert catalog.search("Serum", kind="effect")["items"][0]["preset_path"] == str(effect)
    assert catalog.search("missing")["items"] == []


def test_ambiguous_metadata_is_not_attached_to_favorite(tmp_path):
    favorite = preset(tmp_path, "Effects/Custom/Echo.fst")
    for fmt in ("VST", "VST3"):
        preset(tmp_path, f"Installed/Effects/{fmt}/Echo.fst", XFER)
    query = PluginCatalog(tmp_path).search("Echo", source="favorite")
    assert query["total"] == 1
    match = query["items"][0]
    assert match["preset_path"] == str(favorite)
    assert match["format"] is match["vendor"] is match["metadata_source"] is None


def test_oversized_sidecar_is_ignored_and_new_presets_appear(tmp_path):
    file = preset(tmp_path, "Effects/Echo.fst", XFER + "x" * 8192)
    catalog = PluginCatalog(tmp_path)
    assert catalog.search()["items"][0]["vendor"] is None
    preset(tmp_path, "Effects/Echo 2.fst")
    assert catalog.search("echo")["total"] == 2
    assert file.read_bytes() == b"Opaque FL preset fixture"


def test_catalog_skips_symlinked_subtrees_and_presets(tmp_path):
    outside = tmp_path / "outside"
    target = preset(outside, "External.fst")
    folder = tmp_path / "catalog/Effects"
    folder.mkdir(parents=True)
    try:
        (folder / "external").symlink_to(outside, target_is_directory=True)
        (folder / "external.fst").symlink_to(target)
    except OSError:
        pytest.skip("Symlink creation unavailable on this host")
    assert PluginCatalog(folder.parent).search()["total"] == 0


def test_configured_catalog_tool_works_over_stdio_without_fl(tmp_path):
    database = tmp_path / "Thư viện"
    file = preset(database, "Generators/Đàn/Piano.fst")

    async def run():
        params = StdioServerParameters(
            command=sys.executable, args=["-m", "flstudio_mcp", "serve", "--simulate"],
            env={**os.environ, "FL_MCP_LOG_DIR": str(tmp_path / "logs"),
                 "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src"),
                 "FL_MCP_PLUGIN_DATABASE_ROOT": str(database)},
        )
        async with stdio_client(params) as (read, write):
            async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=15)) as s:
                await s.initialize()
                tools = (await s.list_tools()).tools
                search = next(tool for tool in tools if tool.name == "fl_search_plugins")
                assert len(tools) == 65 and search.annotations.readOnlyHint
                result = await s.call_tool(search.name, {"group": "đàn"})
                assert not result.isError
                assert json.loads(result.content[0].text)["items"][0]["preset_path"] == str(file)
                assert (await s.call_tool(search.name, {"limit": 51})).isError

    asyncio.run(run())
