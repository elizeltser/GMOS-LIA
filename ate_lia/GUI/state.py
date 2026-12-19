"""The GUI's remembered choices (REQUIREMENTS G-FILE-4).

``~/.config/gmos-lia-gui/state.json`` (``$XDG_CONFIG_HOME`` is honoured; the
environment variable ``GMOS_LIA_GUI_STATE`` names another file, used by the
tests). Never inside the repository. A missing or broken file gives an empty
state.

No toolkit import.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


def default_state_path() -> Path:
    override = os.environ.get("GMOS_LIA_GUI_STATE")
    if override:
        return Path(override)
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "gmos-lia-gui" / "state.json"


@dataclass
class GuiState:
    last_experiment: str | None = None
    config_files: dict[str, str] = field(default_factory=dict)  # experiment → path
    result_names: dict[str, str] = field(default_factory=dict)  # experiment → name
    path: Path = field(default_factory=default_state_path)

    @classmethod
    def load(cls, path: Path | None = None) -> GuiState:
        path = Path(path) if path is not None else default_state_path()
        try:
            data: Any = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}

        def _str_dict(value: Any) -> dict[str, str]:
            if not isinstance(value, dict):
                return {}
            return {str(k): str(v) for k, v in value.items() if isinstance(v, str)}

        last = data.get("last_experiment")
        return cls(
            last_experiment=last if isinstance(last, str) else None,
            config_files=_str_dict(data.get("config_files")),
            result_names=_str_dict(data.get("result_names")),
            path=path,
        )

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "last_experiment": self.last_experiment,
            "config_files": self.config_files,
            "result_names": self.result_names,
        }
        tmp = self.path.with_name(self.path.name + ".tmp")
        tmp.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp, self.path)

    def config_file_for(self, experiment: str) -> Path | None:
        """The last config file used for ``experiment``, if it still exists."""
        value = self.config_files.get(experiment)
        if value and Path(value).is_file():
            return Path(value)
        return None

    def remember(
        self,
        experiment: str,
        config_file: Path | None = None,
        result_name: str | None = None,
    ) -> None:
        self.last_experiment = experiment
        if config_file is not None:
            self.config_files[experiment] = str(Path(config_file).absolute())
        if result_name is not None:
            self.result_names[experiment] = result_name
