"""The state behind the main window, without any toolkit (REQUIREMENTS §4).

``ConfigSession`` holds one experiment's open config: the TOML document, the
field specs of ``[experiment]`` and ``[ate]``, and for every field its value and
whether it is overridden in the file (G-CFG-3). The Tkinter form reads and
writes ``FieldState`` objects only; saving, validation and run preparation
happen here, so they are tested without a display.

``prepare_run`` does the G-RUN-1 steps after validation: save the config,
build the command (``shell_export.build_command``), create the run record and
return a ready, not yet started ``Runner``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import registry
from .config_io import (
    ConfigDocument,
    ValidationResult,
    read_help_texts,
    validate_text,
)
from .paths import DEFAULT_CONFIGS_DIR, REPO_ROOT
from .registry import ExperimentInfo
from .results import ResultTarget, propose_name, result_target, valid_name
from .runner import KeyMode, RunLock, RunRecord, Runner
from .schema import FieldSpec, describe, to_toml_value
from .shell_export import build_block, build_command, command_string


class ExampleFileError(ValueError):
    """Writing to a ``*.example.toml`` is refused (G-FILE-2)."""


def is_example_file(path: Path | None) -> bool:
    return path is not None and Path(path).name.endswith(".example.toml")


def default_value(spec: FieldSpec) -> Any:
    if spec.required:
        return None
    return to_toml_value(spec, spec.default)


@dataclass
class FieldState:
    spec: FieldSpec
    overridden: bool
    value: Any  # TOML form; None = not set (optional) / empty (required)

    def reset(self) -> None:
        """G-CFG-3 "reset to default": the key is left out of the TOML."""
        self.overridden = False
        self.value = default_value(self.spec)

    def set(self, value: Any) -> None:
        self.value = value
        self.overridden = True


def _field_states(
    specs: list[FieldSpec], values: dict[str, Any]
) -> dict[str, FieldState]:
    states: dict[str, FieldState] = {}
    for spec in specs:
        if spec.name in values:
            states[spec.name] = FieldState(spec, True, values[spec.name])
        else:
            states[spec.name] = FieldState(spec, False, default_value(spec))
    return states


def key_mode_for(info: ExperimentInfo) -> KeyMode:
    if not info.interactive:
        return KeyMode.NONE
    return KeyMode(registry.INTERACTIVE_KEY_MODE)


@dataclass
class ConfigSession:
    info: ExperimentInfo
    doc: ConfigDocument
    experiment_specs: list[FieldSpec]
    ate_specs: list[FieldSpec]
    experiment_fields: dict[str, FieldState] = field(default_factory=dict)
    ate_fields: dict[str, FieldState] = field(default_factory=dict)
    configs_dir: Path = DEFAULT_CONFIGS_DIR
    repo_root: Path = REPO_ROOT
    output_name: str = ""  # used when the experiment has no folder field

    # -- construction -----------------------------------------------------------

    @classmethod
    def open(
        cls,
        info: ExperimentInfo,
        path: Path | None = None,
        *,
        configs_dir: Path = DEFAULT_CONFIGS_DIR,
        repo_root: Path = REPO_ROOT,
    ) -> ConfigSession:
        """Open ``path`` (default: G-FILE-1) for ``info``; no file → empty doc."""
        if path is None:
            path = registry.default_config_path(info.name, configs_dir)
        doc = ConfigDocument.load(path) if path is not None else ConfigDocument.new()
        help_texts = read_help_texts(
            registry.example_config_path(info.name, configs_dir)
        )
        if path is not None:
            for key, text in read_help_texts(path).items():
                help_texts.setdefault(key, text)
        nested = registry.nested_dataclass_fields()
        exp_specs = (
            describe(
                info.config_cls,
                forced=info.forced,
                sweep_fields=registry.sweep_fields(),
                nested_fields=nested,
                help_texts=help_texts,
                help_prefix="experiment",
            )
            if info.config_cls is not None
            else []
        )
        ate_specs = describe(
            registry.ate_config_cls(),
            nested_fields=nested,
            help_texts=help_texts,
            help_prefix="ate",
        )
        session = cls(
            info=info,
            doc=doc,
            experiment_specs=exp_specs,
            ate_specs=ate_specs,
            configs_dir=Path(configs_dir),
            repo_root=Path(repo_root),
        )
        session.reload_fields()
        return session

    def reload_fields(self) -> None:
        self.experiment_fields = _field_states(
            self.experiment_specs, self.doc.table_values("experiment")
        )
        self.ate_fields = _field_states(self.ate_specs, self.doc.table_values("ate"))

    # -- facts ------------------------------------------------------------------

    @property
    def path(self) -> Path | None:
        return self.doc.path

    @property
    def key_mode(self) -> KeyMode:
        return key_mode_for(self.info)

    def unknown_keys(self) -> dict[str, list[str]]:
        return {
            "experiment": self.doc.unknown_keys(
                "experiment", [s.name for s in self.experiment_specs]
            ),
            "ate": self.doc.unknown_keys("ate", [s.name for s in self.ate_specs]),
        }

    def remove_unknown_key(self, table: str, key: str) -> None:
        container = self.doc.doc.get(table)
        if container is not None and key in container:
            del container[key]

    def proposed_save_path(self) -> Path:
        """G-FILE-2: ``<configs>/<experiment>.toml``."""
        return self.configs_dir / f"{self.info.name}.toml"

    def modified(self) -> bool:
        return self.text() != self.doc.original_text

    # -- document ---------------------------------------------------------------

    def apply_to_document(self) -> None:
        """Write the field states into the TOML document (overrides only)."""
        for table, states in (
            ("experiment", self.experiment_fields),
            ("ate", self.ate_fields),
        ):
            values = {
                name: st.value
                for name, st in states.items()
                if st.overridden and not st.spec.is_forced
            }
            known = [n for n, st in states.items() if not st.spec.is_forced]
            self.doc.set_table_values(table, values, known)

    def text(self) -> str:
        self.apply_to_document()
        return self.doc.dumps()

    def validate(self) -> ValidationResult:
        """G-CFG-6, on exactly the text that would be written."""
        return validate_text(
            self.text(),
            self.info,
            experiment_specs=self.experiment_specs,
            ate_specs=self.ate_specs,
        )

    def save(self, path: Path | None = None) -> Path:
        """Save to ``path`` (default: the open file). Refuses ``*.example.toml``."""
        target = Path(path) if path is not None else self.path
        if target is None:
            raise ExampleFileError("this configuration has no file yet: use Save as")
        if is_example_file(target):
            raise ExampleFileError(
                f"{target.name} is an example file; save as "
                f"{self.proposed_save_path().name} (or another name) instead"
            )
        self.apply_to_document()
        return self.doc.save(target)

    # -- result name --------------------------------------------------------------

    def _folder_state(self) -> FieldState | None:
        ff = self.info.result_folder_field
        if ff is not None:
            return self.experiment_fields.get(ff)
        return None

    def current_result_name(self) -> str | None:
        """The name already in the config (folder field) or set as output name."""
        st = self._folder_state()
        if st is not None:
            return st.value if st.overridden and st.value else None
        return self.output_name or None

    def proposed_result_name(self) -> str:
        return propose_name(self.info.name, self.current_result_name())

    def set_result_name(self, name: str) -> None:
        """G-OUT-1: the folder field when the config has one, else --output-name."""
        st = self._folder_state()
        if st is not None:
            st.set(name)
        else:
            self.output_name = name

    def result_target(self, name: str) -> ResultTarget:
        return result_target(self.info, name, self.repo_root)

    def command_output_name(self) -> str | None:
        if self._folder_state() is not None:
            return None
        return self.output_name or None

    # -- command ------------------------------------------------------------------

    def command(self, config_path: Path | None = None) -> list[str]:
        return build_command(
            self.info.name,
            config_path or self.path,
            self.command_output_name(),
            repo_root=self.repo_root,
        )

    def command_line(self, config_path: Path | None = None) -> str:
        return command_string(self.command(config_path))

    def shell_block(self) -> str:
        return build_block(
            self.info.name,
            self.path,
            self.command_output_name(),
            description=self.info.description[:70],
            repo_root=self.repo_root,
        )


# --- run preparation -----------------------------------------------------------


class RunBlocked(RuntimeError):
    """The run cannot start; the message says why."""


@dataclass
class PreparedRun:
    runner: Runner
    record: RunRecord
    command: list[str]
    config_path: Path
    target: ResultTarget


def prepare_run(
    session: ConfigSession,
    result_name: str,
    *,
    debug: bool = False,
    command_override: list[str] | None = None,
) -> PreparedRun:
    """Validate, save, and build the runner of one run (G-RUN-1, G-RUN-6).

    The caller has already asked the user to confirm instrument use (G-RUN-2)
    and an existing result name (G-OUT-4). ``debug`` (G-LOG-3) runs with a copy
    of the config in the run record that sets ``[ate] debug_device_io = true``;
    the saved file is not changed. ``command_override`` replaces the command
    (the tests use a fake CLI).
    """
    problem = valid_name(result_name)
    if problem:
        raise RunBlocked(problem)
    session.set_result_name(result_name)
    result = session.validate()
    if not result.ok:
        raise RunBlocked(f"configuration not valid: {result.message}")
    if session.path is None or is_example_file(session.path):
        raise RunBlocked(
            "save the configuration to its own file (not *.example.toml) first"
        )
    config_path = session.save()

    run_config = config_path
    record_cmd = session.command(config_path)
    record = RunRecord.create(
        session.repo_root,
        session.info.name,
        command_override or record_cmd,
        config_path,
        extra_env={"PYVISA_LIBRARY": "@py"},
    )
    if debug:
        run_config = record.dir / "config_debug.toml"
        debug_doc = ConfigDocument(session.doc.dumps())
        ate = debug_doc.table_values("ate")
        ate["debug_device_io"] = True
        debug_doc.set_table_values("ate", ate, list(ate))
        debug_doc.save(run_config)
    command = command_override or session.command(run_config)
    if debug:
        with open(record.dir / "command.txt", "a", encoding="utf-8") as f:
            f.write("# debug mode (debug_device_io = true): run as\n")
            f.write(command_string(command) + "\n")
    runner = Runner(
        command,
        cwd=session.repo_root,
        experiment=session.info.name,
        key_mode=session.key_mode,
        record=record,
        lock=RunLock.for_repo(session.repo_root),
    )
    return PreparedRun(
        runner, record, command, run_config, session.result_target(result_name)
    )
