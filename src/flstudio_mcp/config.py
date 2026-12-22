import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Config:
    request_port: str = "FL MCP Requests"
    response_port: str = "FL MCP Responses"
    timeout: float = 3.0
    log_dir: Path = Path(".local/logs")
    piano_root: Path | None = None
    piano_state_dir: Path | None = None
    piano_results: str = 'dialog'
    artifact_root: Path | None = None
    song_root: Path | None = None
    ffmpeg_path: Path | None = None
    plugin_database_root: Path | None = None

    def __post_init__(self):
        if self.piano_results not in ('dialog', 'file'):
            raise ValueError('FL_MCP_PIANO_RESULTS must be dialog or file')
        if not self.request_port.strip() or not self.response_port.strip():
            raise ValueError("MIDI port names cannot be empty")
        if self.request_port == self.response_port:
            raise ValueError("Use two distinct MIDI ports to prevent feedback")
        if not 0.1 <= self.timeout <= 10:
            raise ValueError("FL_MCP_TIMEOUT must be between 0.1 and 10 seconds")

    @classmethod
    def from_env(cls):
        base = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "FLStudioMCPPhaseA"
        return cls(
            request_port=os.environ.get("FL_MCP_REQUEST_PORT", "FL MCP Requests"),
            response_port=os.environ.get("FL_MCP_RESPONSE_PORT", "FL MCP Responses"),
            timeout=float(os.environ.get("FL_MCP_TIMEOUT", "3")),
            log_dir=Path(os.environ.get("FL_MCP_LOG_DIR", str(base / "logs"))),
            piano_root=Path(os.environ["FL_MCP_PIANO_ROOT"])
            if os.environ.get("FL_MCP_PIANO_ROOT") else None,
            piano_state_dir=Path(os.environ.get("FL_MCP_PIANO_STATE", str(base / "piano"))),
            piano_results=os.environ.get('FL_MCP_PIANO_RESULTS', 'dialog'),
            artifact_root=Path(os.environ.get('FL_MCP_ARTIFACT_ROOT', str(base / 'artifacts'))),
            song_root=Path(os.environ.get('FL_MCP_SONG_ROOT', str(base / 'songs'))),
            ffmpeg_path=Path(os.environ['FL_MCP_FFMPEG'])
            if os.environ.get('FL_MCP_FFMPEG') else None,
            plugin_database_root=Path(os.environ['FL_MCP_PLUGIN_DATABASE_ROOT'])
            if os.environ.get('FL_MCP_PLUGIN_DATABASE_ROOT') else None,
        )
