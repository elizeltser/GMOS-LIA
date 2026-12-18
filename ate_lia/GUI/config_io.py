"""Read, merge and write experiment TOML files, keeping comments (REQUIREMENTS §5.3).

* ``ConfigDocument`` wraps a tomlkit document. Only the fields the user
  overrides are written; keys the GUI does not know, comments and key order
  stay as they are. Loading and saving a file with no change gives the same
  bytes.
* ``validate_text`` builds the dataclasses with the CLI's own code path
  (``config.load_config`` plus the forced overrides, as ``main.py`` does)
  on the text about to be written (G-CFG-6).
* ``read_help_texts`` takes the help text of each key from the comments of an
  ``*.example.toml`` (G-CFG-5).

No toolkit import.
"""

from __future__ import annotations

import dataclasses
import os
import re
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

import tomlkit
from tomlkit.container import Container
from tomlkit.items import Table
from tomlkit.toml_document import TOMLDocument

from .registry import ExperimentInfo, config_module
from .schema import FieldSpec, missing_required

TABLES: tuple[str, ...] = ("ate", "experiment")


def _unwrap(value: Any) -> Any:
    unwrap = getattr(value, "unwrap", None)
    return unwrap() if callable(unwrap) else value


class ConfigDocument:
    """A TOML config file being edited."""

    def __init__(self, text: str = "", path: Path | None = None) -> None:
        self.path: Path | None = Path(path) if path is not None else None
        self.original_text: str = text
        self.doc: TOMLDocument = tomlkit.parse(text)

    # -- construction ---------------------------------------------------------

    @classmethod
    def load(cls, path: str | Path) -> ConfigDocument:
        path = Path(path)
        # newline="" keeps "\r\n" files byte-identical on save.
        with open(path, encoding="utf-8", newline="") as f:
            text = f.read()
        return cls(text, path)

    @classmethod
    def new(cls, path: Path | None = None) -> ConfigDocument:
        return cls("[ate]\n\n[experiment]\n", path)

    # -- reading --------------------------------------------------------------

    def table_values(self, table: str) -> dict[str, Any]:
        """The keys of ``[table]`` as plain Python values ({} if no such table)."""
        container = self.doc.get(table)
        if container is None:
            return {}
        value = _unwrap(container)
        return dict(value) if isinstance(value, dict) else {}

    def unknown_keys(self, table: str, known: Iterable[str]) -> list[str]:
        known = set(known)
        return [k for k in self.table_values(table) if k not in known]

    # -- writing --------------------------------------------------------------

    def set_table_values(
        self, table: str, values: dict[str, Any], known: Iterable[str]
    ) -> None:
        """Make ``[table]`` hold exactly ``values`` for the ``known`` field names.

        A known field not in ``values`` (or with value ``None``) is removed from
        the file: it falls back to its dataclass default. A key whose value is
        unchanged is left untouched, with its formatting and comment. Keys that
        are not in ``known`` are left as they are.
        """
        values = {k: v for k, v in values.items() if v is not None}
        container = self.doc.get(table)
        if container is None:
            if not values:
                return
            container = tomlkit.table()
            self.doc.add(table, container)
            container = self.doc[table]
        for key in known:
            if key in values:
                _set_value(container, key, values[key])
            elif key in container:
                del container[key]

    def dumps(self) -> str:
        return self.doc.as_string()

    @property
    def modified(self) -> bool:
        return self.dumps() != self.original_text

    def save(self, path: str | Path | None = None) -> Path:
        target = Path(path) if path is not None else self.path
        if target is None:
            raise ValueError("no path to save to")
        text = self.dumps()
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_name(f".{target.name}.tmp")
        with open(tmp, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.replace(tmp, target)
        self.path = target
        self.original_text = text
        return target


def _set_value(container: Any, key: str, value: Any) -> None:
    if key in container:
        existing = container[key]
        if _unwrap(existing) == value:
            return
        if isinstance(value, dict) and isinstance(existing, (Table, Container)):
            for sub_key in list(_unwrap(existing)):
                if sub_key not in value:
                    del existing[sub_key]
            for sub_key, sub_value in value.items():
                _set_value(existing, sub_key, sub_value)
            return
    if isinstance(value, dict):
        tbl = tomlkit.table()
        for sub_key, sub_value in value.items():
            tbl[sub_key] = sub_value
        container[key] = tbl
    else:
        container[key] = value


# --- help texts ----------------------------------------------------------------

_HEADER_RE = re.compile(r"^\s*\[([^\[\]]+)\]\s*(#.*)?$")
_KEY_RE = re.compile(r"^\s*([A-Za-z0-9_-]+)\s*=")


def _comment_text(line: str) -> str:
    text = line.strip()[1:]
    return text[1:] if text.startswith(" ") else text


def read_help_texts(path: str | Path | None) -> dict[str, str]:
    """Help text per dotted key (``"experiment.settle"``, ``"ate.heater1"``,
    ``"ate.heater1.voltage"``): the comment lines directly above the key (no
    blank line in between) plus its inline comment."""
    if path is None or not Path(path).is_file():
        return {}
    text = Path(path).read_text(encoding="utf-8")
    above: dict[str, str] = {}
    pending: list[str] = []
    table = ""
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            pending = []
            continue
        if stripped.startswith("#"):
            pending.append(_comment_text(stripped))
            continue
        header = _HEADER_RE.match(line)
        if header:
            table = header.group(1).strip().replace('"', "")
            if pending:
                above[table] = "\n".join(pending)
            pending = []
            continue
        key = _KEY_RE.match(line)
        if key and table:
            if pending:
                above[f"{table}.{key.group(1)}"] = "\n".join(pending)
        pending = []

    inline: dict[str, str] = {}
    try:
        doc = tomlkit.parse(text)
    except Exception:
        doc = None
    if doc is not None:
        _collect_inline(doc, "", inline)

    result: dict[str, str] = {}
    for key in set(above) | set(inline):
        parts = [p for p in (above.get(key, ""), inline.get(key, "")) if p]
        result[key] = "\n".join(parts)
    return result


def _collect_inline(container: Any, prefix: str, out: dict[str, str]) -> None:
    for key in container:
        item = container.item(key) if hasattr(container, "item") else None
        if item is None:
            continue
        dotted = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(item, Table):
            _collect_inline(item, dotted, out)
            continue
        trivia = getattr(item, "trivia", None)
        comment = getattr(trivia, "comment", "") if trivia is not None else ""
        if comment:
            out[dotted] = _comment_text(comment)


# --- validation ----------------------------------------------------------------


@dataclass
class ValidationResult:
    ok: bool
    message: str = ""
    fields: list[str] = field(default_factory=list)  # field names the error names
    ate_config: Any = None
    experiment_config: Any = None


def build_configs(path: str | Path, info: ExperimentInfo) -> tuple[Any, Any]:
    """The dataclasses the CLI builds for ``--config path`` (same steps as
    ``main.main()``)."""
    cfg = config_module()
    ate_config = cfg.ATEConfig()
    experiment_config = info.config_cls() if info.config_cls else None
    ate_config, loaded = cfg.load_config(str(path), info.config_cls)
    if loaded is not None:
        experiment_config = loaded
    if experiment_config is not None and info.forced:
        experiment_config = dataclasses.replace(experiment_config, **info.forced)
    return ate_config, experiment_config


def fields_named_in(message: str, names: Iterable[str]) -> list[str]:
    """Field names that occur as whole words in an error message."""
    return [
        n
        for n in names
        if re.search(rf"(?<![A-Za-z0-9_]){re.escape(n)}(?![A-Za-z0-9_])", message)
    ]


def validate_text(
    text: str,
    info: ExperimentInfo,
    *,
    experiment_specs: list[FieldSpec] | None = None,
    ate_specs: list[FieldSpec] | None = None,
) -> ValidationResult:
    """G-CFG-6: would the CLI accept this TOML text for this experiment?"""
    try:
        data = tomlkit.parse(text).unwrap()
    except Exception as exc:
        return ValidationResult(False, f"TOML syntax error: {exc}")

    exp_values = data.get("experiment", {}) if isinstance(data, dict) else {}
    ate_values = data.get("ate", {}) if isinstance(data, dict) else {}
    missing = missing_required(experiment_specs or [], exp_values)
    missing += missing_required(ate_specs or [], ate_values)
    if missing:
        return ValidationResult(
            False, f"required field(s) not set: {', '.join(missing)}", missing
        )

    names = [s.name for s in (experiment_specs or [])] + [
        s.name for s in (ate_specs or [])
    ]
    fd, tmp = tempfile.mkstemp(prefix="gmos_gui_validate_", suffix=".toml")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
        ate_config, experiment_config = build_configs(tmp, info)
    except Exception as exc:
        message = f"{type(exc).__name__}: {exc}"
        named = fields_named_in(str(exc), names)
        if isinstance(exc, KeyError) and exc.args:
            # Unknown enum member name: find the key holding that value.
            bad = exc.args[0]
            for table_values in (exp_values, ate_values):
                named += [k for k, v in table_values.items() if v == bad]
        return ValidationResult(False, message, sorted(set(named)))
    finally:
        try:
            os.unlink(tmp)
        except OSError:
            pass
    return ValidationResult(
        True, "", [], ate_config=ate_config, experiment_config=experiment_config
    )
