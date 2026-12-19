"""Config dataclass field → widget description (REQUIREMENTS §5.2).

``describe(config_cls)`` returns one ``FieldSpec`` per dataclass field. The UI
builds its widgets from these specs only, so a field added to ``config.py``
appears in the GUI with no GUI change (G-CFG-1). A type that is not in the
§5.2 table becomes ``Kind.RAW`` (a raw TOML text field with a warning).

This module also converts between the text shown in an entry widget, the
Python value of a config field, and the value written to TOML.

No toolkit import.
"""

from __future__ import annotations

import dataclasses
import enum
import tomllib
import types
import typing
from dataclasses import dataclass, field
from typing import Any

SWEEP_SCALES: tuple[str, ...] = ("linear", "log", "reverse-linear")


class Kind(enum.Enum):
    BOOL = "bool"
    INT = "int"
    FLOAT = "float"
    STR = "str"
    ENUM = "enum"
    LIST = "list"  # list[int|float|str], comma-separated text
    NESTED = "nested"  # nested dataclass in _NESTED_DATACLASS_FIELDS
    RAW = "raw"  # anything else: raw TOML value text


class _Missing:
    def __repr__(self) -> str:
        return "MISSING"


MISSING: Any = _Missing()


class ParseError(ValueError):
    """A text could not be converted to the field's type."""


@dataclass
class FieldSpec:
    name: str
    kind: Kind
    type_hint: Any
    optional: bool = False  # ``X | None``: "not set" checkbox, key left out
    required: bool = False  # no dataclass default: must be filled
    default: Any = MISSING  # Python default value (MISSING if required)
    enum_cls: type[enum.Enum] | None = None
    item_type: type | None = None  # LIST: int, float or str
    sweepable: bool = False  # LIST of float named in _SWEEP_FIELDS
    nested: list[FieldSpec] = field(default_factory=list)
    nested_cls: type | None = None
    forced: Any = MISSING  # value forced by the experiment name (G-CFG-4)
    help: str = ""
    warning: str = ""

    @property
    def is_forced(self) -> bool:
        return self.forced is not MISSING

    def default_text(self) -> str:
        """The dataclass default as shown next to the field."""
        if self.required:
            return "(required)"
        if self.default is None:
            return "not set"
        return format_value(self, to_toml_value(self, self.default))


def _strip_optional(hint: Any) -> tuple[Any, bool]:
    origin = typing.get_origin(hint)
    if origin in (typing.Union, types.UnionType):
        args = [a for a in typing.get_args(hint) if a is not type(None)]
        optional = len(args) < len(typing.get_args(hint))
        if len(args) == 1:
            return args[0], optional
        return hint, optional
    return hint, False


def _field_default(f: dataclasses.Field) -> Any:
    if f.default is not dataclasses.MISSING:
        return f.default
    if f.default_factory is not dataclasses.MISSING:
        return f.default_factory()
    return MISSING


def describe(
    config_cls: type,
    *,
    forced: dict[str, Any] | None = None,
    sweep_fields: tuple[str, ...] | frozenset[str] = (),
    nested_fields: dict[str, type] | None = None,
    help_texts: dict[str, str] | None = None,
    help_prefix: str = "",
) -> list[FieldSpec]:
    """One ``FieldSpec`` per field of ``config_cls``, in declaration order.

    ``help_texts`` maps dotted keys (``"experiment.settle"``) to help text;
    ``help_prefix`` is the table name (``"experiment"`` or ``"ate"``).
    """
    forced = forced or {}
    nested_fields = nested_fields or {}
    help_texts = help_texts or {}
    hints = typing.get_type_hints(config_cls)
    specs: list[FieldSpec] = []
    for f in dataclasses.fields(config_cls):
        hint = hints.get(f.name, f.type)
        inner, optional = _strip_optional(hint)
        default = _field_default(f)
        dotted = f"{help_prefix}.{f.name}" if help_prefix else f.name
        spec = FieldSpec(
            name=f.name,
            kind=Kind.RAW,
            type_hint=hint,
            optional=optional,
            required=default is MISSING,
            default=default,
            forced=forced.get(f.name, MISSING),
            help=help_texts.get(dotted, ""),
        )
        _classify(spec, inner, sweep_fields, nested_fields, help_texts, dotted)
        specs.append(spec)
    return specs


def _classify(
    spec: FieldSpec,
    inner: Any,
    sweep_fields: tuple[str, ...] | frozenset[str],
    nested_fields: dict[str, type],
    help_texts: dict[str, str],
    dotted: str,
) -> None:
    if inner is bool:
        spec.kind = Kind.BOOL
    elif inner is int:
        spec.kind = Kind.INT
    elif inner is float:
        spec.kind = Kind.FLOAT
    elif inner is str:
        spec.kind = Kind.STR
    elif isinstance(inner, type) and issubclass(inner, enum.Enum):
        spec.kind = Kind.ENUM
        spec.enum_cls = inner
    elif typing.get_origin(inner) is list and len(typing.get_args(inner)) == 1:
        item = typing.get_args(inner)[0]
        if item in (int, float, str):
            spec.kind = Kind.LIST
            spec.item_type = item
            spec.sweepable = item is float and spec.name in sweep_fields
        else:
            spec.warning = f"unsupported list item type {item!r}: raw TOML value"
    elif (
        spec.name in nested_fields
        and isinstance(inner, type)
        and dataclasses.is_dataclass(inner)
    ):
        spec.kind = Kind.NESTED
        spec.nested_cls = inner
        spec.nested = describe(inner, help_texts=help_texts, help_prefix=dotted)
    else:
        spec.warning = f"unsupported field type {inner!r}: raw TOML value"


# --- value conversion --------------------------------------------------------


def to_toml_value(spec: FieldSpec, value: Any) -> Any:
    """A Python config value (or a value already in TOML form) → the value
    written to TOML. ``None`` stays ``None`` (meaning: key left out)."""
    if value is None:
        return None
    if spec.kind is Kind.ENUM and isinstance(value, enum.Enum):
        return value.name
    if spec.kind is Kind.NESTED and dataclasses.is_dataclass(value):
        return {
            sub.name: to_toml_value(sub, getattr(value, sub.name))
            for sub in spec.nested
            if getattr(value, sub.name) is not None
        }
    if (
        spec.kind is Kind.FLOAT
        and isinstance(value, int)
        and not isinstance(value, bool)
    ):
        return float(value)
    if isinstance(value, tuple):
        return list(value)
    return value


def format_scalar(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        return repr(value)
    return str(value)


def format_value(spec: FieldSpec, value: Any) -> str:
    """A TOML-form value → the text shown in an entry widget."""
    if value is None:
        return ""
    if spec.kind is Kind.LIST and isinstance(value, list):
        return ", ".join(format_scalar(v) for v in value)
    if spec.kind is Kind.LIST and isinstance(value, dict):
        return format_raw(value)
    if spec.kind is Kind.RAW:
        return format_raw(value)
    if spec.kind is Kind.NESTED and isinstance(value, dict):
        return format_raw(value)
    return format_scalar(value)


def format_raw(value: Any) -> str:
    """A Python value as a TOML value expression (``[1, 2]``, ``"x"``, ``{a = 1}``)."""
    import tomlkit

    doc = tomlkit.document()
    if isinstance(value, dict):
        tbl = tomlkit.inline_table()
        tbl.update(value)
        doc["v"] = tbl
    else:
        doc["v"] = value
    return doc.as_string().split("=", 1)[1].strip()


def _parse_scalar(item_type: type, text: str, name: str) -> Any:
    text = text.strip()
    try:
        if item_type is int:
            return int(text)
        if item_type is float:
            return float(text)
    except ValueError:
        raise ParseError(
            f"{name}: {text!r} is not a valid {item_type.__name__}"
        ) from None
    return text


def parse_text(spec: FieldSpec, text: str) -> Any:
    """Entry text → TOML-form value, for INT, FLOAT, STR, LIST and RAW fields.

    FLOAT accepts ``1e-4`` notation. LIST is comma-separated; an empty text is
    an empty list. RAW is parsed as a TOML value expression.
    """
    if spec.kind is Kind.INT:
        return _parse_scalar(int, text, spec.name)
    if spec.kind is Kind.FLOAT:
        return _parse_scalar(float, text, spec.name)
    if spec.kind is Kind.STR:
        return text
    if spec.kind is Kind.LIST:
        assert spec.item_type is not None
        parts = [p for p in text.split(",")]
        if len(parts) == 1 and not parts[0].strip():
            return []
        return [_parse_scalar(spec.item_type, p, spec.name) for p in parts]
    if spec.kind is Kind.RAW:
        return parse_raw(text, spec.name)
    raise ParseError(f"{spec.name}: field kind {spec.kind.value} has no text form")


def parse_raw(text: str, name: str = "value") -> Any:
    try:
        return tomllib.loads(f"v = {text}")["v"]
    except tomllib.TOMLDecodeError as exc:
        raise ParseError(f"{name}: not a TOML value ({exc})") from None


def sweep_preview(start: float, stop: float, num: int, scale: str) -> list[float]:
    """The values a ``Sweep`` sub-table expands to, with the CLI's own code."""
    from .registry import config_module

    sweep_cls = config_module().Sweep
    return sweep_cls(start=start, stop=stop, num=num, scale=scale).to_list()


def is_sweep_table(value: Any) -> bool:
    return isinstance(value, dict) and {"start", "stop", "num"} <= set(value)


def missing_required(specs: list[FieldSpec], values: dict[str, Any]) -> list[str]:
    """Names of required fields (no dataclass default) absent from ``values``."""
    return [
        s.name
        for s in specs
        if s.required and not s.is_forced and values.get(s.name) is None
    ]
