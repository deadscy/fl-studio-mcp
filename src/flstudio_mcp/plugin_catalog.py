"""Search the configured FL Plugin database without opening presets or loading plugins."""

import os
import stat
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

CatalogKind = Literal["all", "generator", "effect"]
CatalogSource = Literal["all", "favorite", "installed"]
KINDS = {"generators": "generator", "effects": "effect"}
SCAN_SECTIONS = {(): {*KINDS, "installed"}, ("installed",): KINDS}
FORMATS = {"fruity": "Fruity", "vst": "VST", "vst3": "VST3", "clap": "CLAP", "au": "AU"}
METADATA_KEYS = {
    "ps_name": "plugin_name",
    "ps_file_vendorname_0": "vendor",
    "ps_file_category_0": "category",
}
SCAN_LIMIT = 20000
SIDECAR_LIMIT = 8192


def normalized(value):
    return unicodedata.normalize("NFKC", value).casefold()


def ordinary_path(path, is_type):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    return is_type(info.st_mode) and not (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def read_sidecar(path):
    try:
        if not ordinary_path(path, stat.S_ISREG):
            return {}
        with path.open("rb") as stream:
            data = stream.read(SIDECAR_LIMIT + 1)
    except OSError:
        return {}
    if len(data) > SIDECAR_LIMIT:
        return {}
    try:
        encoding = "utf-16" if data.startswith((b"\xff\xfe", b"\xfe\xff")) else "utf-8-sig"
        content = data.decode(encoding)
    except UnicodeDecodeError:
        content = data.decode("cp1252", errors="replace")
    fields = {}
    for line in content.splitlines():
        key, separator, value = line.partition("=")
        key, value = key.strip().lower(), value.strip()
        if separator and (key in METADATA_KEYS or key == "ps_files"):
            if key in fields:
                return {}
            fields[key] = value
    metadata = {}
    for key, label in METADATA_KEYS.items():
        if key != "ps_name" and fields.get("ps_files") != "1":
            continue
        value = fields.get(key, "")
        if 0 < len(value) <= 160 and value.isprintable():
            metadata[label] = value
    return metadata


@dataclass(frozen=True)
class Preset:
    relative: Path
    kind: str
    source: str
    folders: tuple[str, ...]
    format: str | None
    metadata: dict

    @property
    def name(self):
        return self.relative.stem


class PluginCatalog:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()

    def _presets(self):
        if not self.root.is_dir():
            raise ValueError("Configured FL Plugin database folder is unavailable")

        def raise_scan_error(error):
            raise error

        count = 0
        for folder, directories, files in os.walk(self.root, onerror=raise_scan_error):
            folder = Path(folder)
            parts = folder.relative_to(self.root).parts
            section = tuple(part.casefold() for part in parts)
            allowed = SCAN_SECTIONS.get(section)
            count += len(directories) + len(files)
            if count > SCAN_LIMIT:
                raise ValueError("FL Plugin database exceeds the supported scan size")
            directories[:] = [
                name for name in directories
                if (allowed is None or name.casefold() in allowed)
                and ordinary_path(folder / name, stat.S_ISDIR)
            ]
            source = "installed" if section[:1] == ("installed",) else "favorite"
            classification = parts[1:] if source == "installed" else parts
            if not classification:
                continue
            kind = KINDS[classification[0].casefold()]
            groups = classification[1:]
            fmt = FORMATS.get(groups[0].casefold()) if source == "installed" and groups else None
            for name in files:
                path = folder / name
                if path.suffix.casefold() == ".fst" and ordinary_path(path, stat.S_ISREG):
                    yield Preset(path.relative_to(self.root), kind, source, groups, fmt,
                                 read_sidecar(path.with_suffix(".nfo")))

    def _items(self):
        entries = list(self._presets())
        installed = defaultdict(list)
        for entry in entries:
            if entry.source == "installed":
                installed[entry.kind, normalized(entry.name)].append(entry)

        for entry in entries:
            name = normalized(entry.name)
            fmt, metadata = entry.format, entry.metadata
            metadata_source = "sidecar" if metadata else None
            candidates = installed[entry.kind, name] if entry.source == "favorite" else []
            if len(candidates) == 1:
                candidate = candidates[0]
                fmt = candidate.format
                if not metadata and candidate.metadata:
                    metadata, metadata_source = candidate.metadata, "installed_name_match"
            yield {
                "name": entry.name, "kind": entry.kind, "source": entry.source,
                "groups": list(entry.folders), "format": fmt,
                "plugin_name": metadata.get("plugin_name"), "vendor": metadata.get("vendor"),
                "category": metadata.get("category"), "metadata_source": metadata_source,
                "relative_path": entry.relative.as_posix(),
                "preset_path": str(self.root / entry.relative),
            }

    def lookup(self, relative_path):
        for item in self._items():
            if item["relative_path"] == relative_path:
                return item
        raise ValueError("Preset is absent from the configured catalog; search again")

    def search(self, query="", *, kind="all", group="", source="all", start=0, limit=20):
        phrase = normalized(query).strip()
        terms = phrase.split()
        group = normalized(group).strip()
        matches = []
        for item in self._items():
            if kind not in ("all", item["kind"]) or source not in ("all", item["source"]):
                continue
            if group and group not in map(normalized, item["groups"]):
                continue
            fields = (item["name"], *item["groups"], item["format"], item["plugin_name"],
                      item["vendor"], item["category"])
            haystack = normalized(" ".join(field for field in fields if field))
            if not all(term in haystack for term in terms):
                continue
            name = normalized(item["name"])
            relative = item["relative_path"]
            matches.append((
                (bool(phrase) and name != phrase, not name.startswith(phrase),
                 item["source"] != "favorite", name, normalized(relative), relative), item,
            ))
        matches.sort(key=lambda match: match[0])
        items = [item for _, item in matches[start:start + limit]]
        stop = start + len(items)
        return {"total": len(matches), "start": start, "returned": len(items),
                "next_start": stop if stop < len(matches) else None, "items": items}
