"""Explicit CLI wiring of the optional UI adapter; ordinary server stays unchanged."""

from pathlib import Path

from .desktop_driver import AgentDesktop
from .desktop_jobs import DesktopWorkflow


def add_options(parser, required=False):
    parser.add_argument(
        "--desktop-executable",
        type=Path,
        required=required,
        help="Opt in with the native Windows agent-desktop.exe; no npm wrapper",
    )
    parser.add_argument(
        "--desktop-sha256",
        required=required,
        help="Expected lowercase SHA256 of the reviewed executable",
    )
    parser.add_argument(
        "--desktop-state-root", type=Path, help="Dedicated local UI journal/evidence directory"
    )


def create_desktop(args, config, client, artifacts):
    if not args.desktop_executable:
        if args.desktop_sha256 or args.desktop_state_root:
            raise ValueError("Desktop SHA/state requires explicit --desktop-executable")
        return None
    return DesktopWorkflow(
        AgentDesktop(
            args.desktop_executable,
            args.desktop_sha256,
            args.desktop_state_root or config.log_dir.parent / "desktop",
        ),
        artifacts,
        client,
    )
