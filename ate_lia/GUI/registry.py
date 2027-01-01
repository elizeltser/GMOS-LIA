"""Experiment list and config metadata, taken from the CLI itself (REQUIREMENTS §5.1).

The experiment list is ``_EXPERIMENTS`` in ``ate_lia/sources/main.py``; this
module keeps no second list, only the facts the CLI does not record:
which experiments touch no instruments, which ones read keys from a terminal,
and which config field names the result sub-folder.

Importing ``main`` runs nothing (``main()`` is guarded by ``__main__``), but it
imports ``setups`` and ``ATE`` (pyvisa) and calls ``logging.basicConfig``.

No toolkit import.

``_EXPERIMENTS``, ``_SWEEP_FIELDS`` and ``_NESTED_DATACLASS_FIELDS`` are private
by name; they are imported as they are (REQUIREMENTS §6).
"""

from __future__ import annotations

import importlib
import importlib.util
import inspect
import sys
from dataclasses import dataclass, fields, is_dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

from .paths import CLI_PATH, DEFAULT_CONFIGS_DIR, SOURCES_DIR

# G-EXP-1: experiments that touch no instruments.
ANALYSIS_ONLY: frozenset[str] = frozenset(
    {"lia_digest_sweep", "lia_drift_evolution", "heater_slope_table", "dwell_analysis"}
)

# §5.5: experiments that read single keys from a terminal (Enter = mark,
# Esc = stop) and therefore run on a pseudo-terminal.
INTERACTIVE: frozenset[str] = frozenset(
    {"lia_gas_response_interactive", "lia_gas_frequency_sweep"}
)

# How marks/stops reach the interactive experiments: "lines" (``mark``/``stop``
# lines on a stdin pipe, the CLI's line mode when stdin is not a terminal) or
# "pty" (Enter/Esc on a pseudo-terminal, the fallback for a CLI without line
# mode). Switching needs no UI change (runner.KeyMode).
INTERACTIVE_KEY_MODE: str = "lines"

# G-OUT-1: the config field that names the result sub-folder. Default: the
# field ``session_folder`` if the config has it. Exceptions, read from the
# setups: snap_sweep uses ``sweep_folder``; readout mode (``lia_readout``) and
# snap_only (``lia_snap_only``) ignore the folder fields and use
# ``--output-name`` as a file stem.
_RESULT_FOLDER_FIELD: dict[str, str | None] = {
    "lia_snap_sweep": "sweep_folder",
    "lia_snap_only": None,
    "lia_readout": None,
}

_CLI_MODULE_NAME = "gmos_lia_cli_main"


@dataclass(frozen=True)
class ExperimentInfo:
    """One ``_EXPERIMENTS`` entry plus the facts the GUI needs about it."""

    name: str
    setup_cls: type
    config_cls: type | None
    ctor_kwargs: dict[str, Any]
    forced: dict[str, Any]
    touches_instruments: bool
    interactive: bool
    description: str
    default_config_path: Path | None
    result_folder_field: str | None

    @property
    def setup_name(self) -> str:
        """``Results/<setup_name>/`` is where the run writes."""
        return self.setup_cls.__name__

    @property
    def group(self) -> str:
        return (
            "drives instruments"
            if self.touches_instruments
            else ("analysis only (no instruments)")
        )


def _ensure_sources_on_path() -> None:
    src = str(SOURCES_DIR)
    if src not in sys.path:
        sys.path.insert(0, src)


def cli_module() -> ModuleType:
    """Import ``ate_lia/sources/main.py`` once (under a private module name, so
    it never clashes with another module called ``main``)."""
    cached = sys.modules.get(_CLI_MODULE_NAME)
    if cached is not None:
        return cached
    _ensure_sources_on_path()
    spec = importlib.util.spec_from_file_location(_CLI_MODULE_NAME, CLI_PATH)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {CLI_PATH}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[_CLI_MODULE_NAME] = module
    try:
        spec.loader.exec_module(module)
    except BaseException:
        del sys.modules[_CLI_MODULE_NAME]
        raise
    return module


def config_module() -> ModuleType:
    """The ``config`` module of ``ate_lia/sources`` (the one ``main`` uses)."""
    cli_module()
    return importlib.import_module("config")


def first_paragraph(doc: str | None) -> str:
    """First paragraph of a docstring, joined into one line."""
    if not doc:
        return ""
    text = inspect.cleandoc(doc)
    para = text.split("\n\n", 1)[0]
    return " ".join(line.strip() for line in para.splitlines()).strip()


def _description(setup_cls: type, config_cls: type | None) -> str:
    # G-EXP-2: the setup class docstring. Several setups have none (and the
    # LIAMeasurementSetup modes share one class), so fall back to the config
    # dataclass docstring, which then is the more specific text.
    text = first_paragraph(setup_cls.__doc__)
    if not text and config_cls is not None:
        text = first_paragraph(config_cls.__doc__)
    return text


def default_config_path(name: str, configs_dir: Path | None = None) -> Path | None:
    """G-FILE-1: ``<experiment>.toml`` if it exists, else ``<experiment>.example.toml``,
    else ``None``."""
    base = Path(configs_dir) if configs_dir is not None else DEFAULT_CONFIGS_DIR
    for candidate in (base / f"{name}.toml", base / f"{name}.example.toml"):
        if candidate.is_file():
            return candidate
    return None


def example_config_path(name: str, configs_dir: Path | None = None) -> Path | None:
    """The ``<experiment>.example.toml`` (help texts, G-CFG-5), or ``None``."""
    base = Path(configs_dir) if configs_dir is not None else DEFAULT_CONFIGS_DIR
    path = base / f"{name}.example.toml"
    return path if path.is_file() else None


def _result_folder_field(name: str, config_cls: type | None) -> str | None:
    if config_cls is None or not is_dataclass(config_cls):
        return None
    names = {f.name for f in fields(config_cls)}
    if name in _RESULT_FOLDER_FIELD:
        candidate = _RESULT_FOLDER_FIELD[name]
        return candidate if candidate in names else None
    return "session_folder" if "session_folder" in names else None


def load_experiments(configs_dir: Path | None = None) -> dict[str, ExperimentInfo]:
    """Every CLI experiment, in ``_EXPERIMENTS`` order."""
    experiments: dict[str, Any] = cli_module()._EXPERIMENTS
    result: dict[str, ExperimentInfo] = {}
    for name, (setup_cls, config_cls, ctor_kwargs, forced) in experiments.items():
        result[name] = ExperimentInfo(
            name=name,
            setup_cls=setup_cls,
            config_cls=config_cls,
            ctor_kwargs=dict(ctor_kwargs),
            forced=dict(forced),
            touches_instruments=name not in ANALYSIS_ONLY,
            interactive=name in INTERACTIVE,
            description=_description(setup_cls, config_cls),
            default_config_path=default_config_path(name, configs_dir),
            result_folder_field=_result_folder_field(name, config_cls),
        )
    return result


def grouped(experiments: dict[str, ExperimentInfo]) -> dict[str, list[ExperimentInfo]]:
    """G-EXP-1: instrument experiments first, then the analysis-only ones."""
    groups: dict[str, list[ExperimentInfo]] = {
        "drives instruments": [],
        "analysis only (no instruments)": [],
    }
    for info in experiments.values():
        groups[info.group].append(info)
    return groups


def sweep_fields() -> tuple[str, ...]:
    return tuple(config_module()._SWEEP_FIELDS)


def nested_dataclass_fields() -> dict[str, type]:
    return dict(config_module()._NESTED_DATACLASS_FIELDS)


def ate_config_cls() -> type:
    return config_module().ATEConfig
