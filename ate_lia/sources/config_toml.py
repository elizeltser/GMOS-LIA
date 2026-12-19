"""
Write the configuration of a run back to TOML (``config_used.toml``).

The inverse of ``config.load_config`` for the config dataclasses in
``config.py``: ``load_config`` on the text written here gives back equal
dataclasses. Only what those dataclasses hold is supported, so no TOML library
is needed:

- ``bool``, ``int``, ``float`` (including ``inf``/``nan``) and ``str`` values;
- ``Enum`` values, written as the member name (``sensitivity = "MV500"``),
  which ``load_config`` turns back into the member;
- lists (or tuples) of the above, written as literal TOML arrays (swept fields
  were already expanded to lists when the config was loaded);
- nested dataclasses (``heater1``/``heater3`` = ``HeaterConfig``), written as
  a sub-table such as ``[ate.heater1]``;
- ``None`` fields are left out, so they load back as their default. This is
  exact as long as a field that can be ``None`` has ``None`` as its default,
  which holds for every config dataclass in ``config.py``.
"""

import dataclasses
import math
import numbers
from enum import Enum
from typing import Any


def _toml_string(value: str) -> str:
    out = ['"']
    for ch in value:
        code = ord(ch)
        if ch == '"':
            out.append('\\"')
        elif ch == "\\":
            out.append("\\\\")
        elif ch == "\n":
            out.append("\\n")
        elif ch == "\t":
            out.append("\\t")
        elif ch == "\r":
            out.append("\\r")
        elif code < 0x20 or code == 0x7F:
            out.append(f"\\u{code:04X}")
        else:
            out.append(ch)
    out.append('"')
    return "".join(out)


def _toml_float(value: float) -> str:
    if math.isnan(value):
        return "nan"
    if math.isinf(value):
        return "inf" if value > 0 else "-inf"
    # repr gives e.g. "1.0", "1e-05", "1.5e+20": all valid TOML floats.
    return repr(float(value))


def _toml_value(value: Any, where: str) -> str:
    if isinstance(value, Enum):
        return _toml_string(value.name)
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, numbers.Integral):
        return str(int(value))
    if isinstance(value, numbers.Real):
        return _toml_float(float(value))
    if isinstance(value, str):
        return _toml_string(value)
    if isinstance(value, (list, tuple)):
        items = []
        for i, item in enumerate(value):
            if item is None or isinstance(item, (list, tuple, dict)) or (
                dataclasses.is_dataclass(item)
            ):
                raise TypeError(f"{where}[{i}]: unsupported list item {item!r}")
            items.append(_toml_value(item, f"{where}[{i}]"))
        return "[" + ", ".join(items) + "]"
    raise TypeError(f"{where}: cannot write {type(value).__name__} value {value!r}")


def _table_lines(name: str, obj: Any) -> list[str]:
    """Lines of the ``[name]`` table for dataclass ``obj``, followed by the
    sub-tables of its nested dataclass fields."""
    lines = [f"[{name}]"]
    nested: list[tuple[str, Any]] = []
    for f in dataclasses.fields(obj):
        value = getattr(obj, f.name)
        if value is None:
            continue
        if dataclasses.is_dataclass(value) and not isinstance(value, type):
            nested.append((f.name, value))
            continue
        lines.append(f"{f.name} = {_toml_value(value, f'{name}.{f.name}')}")
    for key, value in nested:
        lines.append("")
        lines.extend(_table_lines(f"{name}.{key}", value))
    return lines


def dump_config_toml(
    ate_config: Any, experiment_config: Any = None, header: str = ""
) -> str:
    """Return TOML text with an ``[ate]`` table for ``ate_config`` and, unless
    ``experiment_config`` is ``None``, an ``[experiment]`` table for it. Every
    field is written, defaults included (``None`` fields are left out).
    ``header`` is written first as ``#`` comment lines."""
    lines: list[str] = []
    for text in header.splitlines():
        lines.append(f"# {text}".rstrip())
    if lines:
        lines.append("")
    lines.extend(_table_lines("ate", ate_config))
    if experiment_config is not None:
        lines.append("")
        lines.extend(_table_lines("experiment", experiment_config))
    return "\n".join(lines) + "\n"


def write_config_toml(
    path: str, ate_config: Any, experiment_config: Any = None, header: str = ""
) -> str:
    """Write ``dump_config_toml(...)`` to ``path`` (UTF-8) and return ``path``."""
    text = dump_config_toml(ate_config, experiment_config, header)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return path
