"""Pinned, optional agent-desktop native CLI. No shell or physical input fallback."""

import hashlib
import logging
import os
import re
import subprocess
import tempfile
import uuid
from pathlib import Path

from .controller import BridgeError
from .piano import strict_json

LOG = logging.getLogger(__name__)
LIMIT = 4 * 1024 * 1024
COMMANDS = frozenset(("version", "status", "list-windows", "snapshot", "set-value", "click"))


class DesktopError(BridgeError):
    def __init__(self, code, message, envelope=None):
        super().__init__(code, message)
        self.envelope = envelope


def local_path(value, directory=False):
    path = Path(value).expanduser().absolute()
    if path.resolve() != path or path.is_symlink() or str(path).startswith(("\\\\", "//")):
        raise ValueError("Desktop paths must be explicit unredirected local paths")
    if directory:
        path.mkdir(parents=True, exist_ok=True)
    return path


class AgentDesktop:
    def __init__(self, executable, expected_sha256, root):
        self.executable = local_path(executable)
        if not self.executable.is_file() or self.executable.suffix.lower() != ".exe":
            raise ValueError("Pass the native agent-desktop .exe, not a shell/npm wrapper")
        if not isinstance(expected_sha256, str) or not re.fullmatch(
            "[0-9a-f]{64}", expected_sha256
        ):
            raise ValueError("An explicit lowercase executable SHA256 is required")
        self.sha256 = expected_sha256
        self.root = local_path(root, directory=True)
        self.evidence = local_path(self.root / "evidence", directory=True)
        # The CLI creates its own private state with its Windows ACL policy.
        # Precreating this directory with inherited ACLs breaks that contract.
        self.home = local_path(self.root / "adapter-state")

    def verify_binary(self):
        if local_path(self.executable) != self.executable:
            raise ValueError("Desktop executable redirected")
        digest = hashlib.sha256(self.executable.read_bytes()).hexdigest()
        if digest != self.sha256:
            raise DesktopError("desktop_binary_changed", "Pinned agent-desktop binary changed")

    def run(self, *args):
        if not args or args[0] not in COMMANDS or any(x == "--headed" for x in args):
            raise ValueError("Desktop command is outside the semantic I3 allowlist")
        self.verify_binary()
        identity = uuid.uuid4().hex
        with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
            try:
                result = subprocess.run(
                    [str(self.executable), *args],
                    shell=False,
                    stdin=subprocess.DEVNULL,
                    stdout=stdout,
                    stderr=stderr,
                    timeout=12,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                    env={**os.environ, "AGENT_DESKTOP_HOME": str(self.home)},
                )
            except (subprocess.TimeoutExpired, OSError) as exc:
                raise DesktopError(
                    "desktop_delivery_unknown", "Native CLI interrupted; inspect before any retry"
                ) from exc
            stdout.seek(0)
            stderr.seek(0)
            raw, errors = stdout.read(LIMIT + 1), stderr.read(65537)
        # Raw desktop content stays local; do not copy these files into a release.
        for suffix, content in (("json", raw[:LIMIT]), ("stderr", errors[:65536])):
            path = local_path(self.evidence / (identity + "." + suffix))
            with path.open("xb") as stream:
                stream.write(content)
        if len(raw) > LIMIT or len(errors) > 65536:
            raise DesktopError("desktop_output_limit", "Native CLI exceeded output budget")
        try:
            value = strict_json(raw.decode("utf-8-sig"), LIMIT)
        except (ValueError, UnicodeError, RecursionError) as exc:
            raise DesktopError("desktop_invalid_response", "Invalid native CLI envelope") from exc
        if (
            not isinstance(value, dict)
            or value.get("version") != "2.6"
            or type(value.get("ok")) is not bool
            or value.get("command") != args[0]
            or (value["ok"] and result.returncode != 0)
        ):
            raise DesktopError("desktop_invalid_response", "Native CLI contract mismatch")
        LOG.info("desktop command=%s ok=%s evidence=%s", args[0], value["ok"], identity)
        if not value["ok"]:
            error = value.get("error", {})
            raise DesktopError(
                str(error.get("code", "desktop_error")),
                str(error.get("message", "Native desktop command failed")),
                value,
            )
        return value["data"]

    def status(self):
        version = self.run("version")
        if version.get("version") != "1.2.0" or version.get("os") != "windows":
            raise DesktopError("desktop_version", "I3 requires the tested Windows version1.2.0")
        return {
            "enabled": True,
            "executable": str(self.executable),
            "sha256": self.sha256,
            "version": version,
            "adapter": self.run("status"),
            "physical_input": False,
            "automatic_retry": False,
            "source_identity_machine_verified": False,
        }

    def windows(self):
        value = self.run("list-windows", "--app", "FL64", "--timeout-ms", "5000")
        if not isinstance(value, list) or len(value) > 64:
            raise DesktopError("desktop_inventory", "Invalid/busy FL window inventory")
        for item in value:
            if (
                not isinstance(item, dict)
                or item.get("app_name", "").casefold() != "fl64.exe"
                or type(item.get("pid")) is not int
                or not isinstance(item.get("process_instance"), str)
                or not re.fullmatch(r"w-\d+", item.get("id", ""))
            ):
                raise DesktopError("desktop_inventory", "Unproven FL window/process identity")
        return value

    def snapshot(self, window_id):
        if not re.fullmatch(r"w-\d+", window_id):
            raise ValueError("Use an observed native window ID")
        value = self.run(
            "snapshot", "--window-id", window_id, "--max-depth", "30", "--timeout-ms", "8000"
        )
        if (
            value.get("app", "").casefold() != "fl64.exe"
            or value.get("complete") is not True
            or value.get("window", {}).get("id") != window_id
            or not isinstance(value.get("tree"), dict)
        ):
            raise DesktopError("desktop_incomplete", "Complete pinned FL snapshot required")
        return value

    def act(self, command, ref, value=None):
        if command not in ("set-value", "click") or not re.fullmatch(r"@s[a-z0-9]+:e\d+", ref):
            raise ValueError("Use a qualified ref from the fresh dialog snapshot")
        args = [command, ref]
        if command == "set-value":
            args.append(value)
        return self.run(*args, "--timeout-ms", "3000")


def nodes(tree):
    pending, count = [tree], 0
    while pending:
        node = pending.pop()
        count += 1
        if count > 20000 or not isinstance(node, dict):
            raise DesktopError("desktop_tree_limit", "Invalid or oversized UI tree")
        yield node
        children = node.get("children", [])
        if not isinstance(children, list):
            raise DesktopError("desktop_tree_limit", "Invalid UI children")
        pending.extend(reversed(children))


def native_id(node):
    identity = node.get("native_id", {})
    return identity.get("value") if identity.get("kind") == "automation_id" else None


def one(items, label):
    values = list(items)
    if len(values) != 1:
        raise DesktopError("desktop_ambiguous", "Expected exactly one " + label)
    return values[0]


def file_dialog(snapshot, action):
    tree = snapshot["tree"]
    opening = action == "open_project"
    title = "Open" if opening else "Save As"
    if tree.get("name") != title or "modal" not in tree.get("states", []):
        raise DesktopError("desktop_wrong_dialog", "Open the intended native file dialog first")
    all_nodes = list(nodes(tree))
    # The live FL Open dialog uses the classic 1148/1136 controls; Save As
    # uses the modern FileNameControlHost/1001 and FileTypeControlHost layout.
    host = one(
        (
            n
            for n in all_nodes
            if native_id(n) == ("1148" if opening else "FileNameControlHost")
            and n.get("role") == "combobox"
        ),
        "filename host",
    )
    field = one(
        (
            n
            for n in nodes(host)
            if native_id(n) == ("1148" if opening else "1001") and n.get("role") == "textfield"
        ),
        "filename text field",
    )
    kind = one(
        (
            n
            for n in all_nodes
            if native_id(n) == ("1136" if opening else "FileTypeControlHost")
            and n.get("role") == "combobox"
        ),
        "file type",
    )
    extension = "wav" if action == "export_wav" else "flp"
    extensions = re.findall(r"\*\.([a-z0-9]+)", kind.get("value", "").casefold())
    if (opening and extension not in extensions) or (not opening and extensions != [extension]):
        raise DesktopError("desktop_wrong_file_type", "Dialog filter is not the expected file type")
    button = one(
        (n for n in all_nodes if native_id(n) == "1" and n.get("role") == "button"),
        "dialog submit button",
    )
    for node, operation in ((field, "SetValue"), (button, "Click")):
        if (
            operation not in node.get("available_actions", [])
            or not node.get("ref_id")
            or {"disabled", "offscreen"} & set(node.get("states", []))
        ):
            raise DesktopError("desktop_not_actionable", "Required dialog control unavailable")
    if button.get("name", "").replace("&", "") != ("Open" if opening else "Save"):
        raise DesktopError("desktop_wrong_dialog", "Unrecognized submit control")
    return {"field": field, "button": button, "file_type": kind["value"]}
