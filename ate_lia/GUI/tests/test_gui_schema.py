"""schema: dataclass field -> widget description (no display needed)."""

import enum
from dataclasses import dataclass, field

import pytest

from ate_lia.GUI import registry
from ate_lia.GUI.schema import (
    MISSING,
    Kind,
    ParseError,
    describe,
    format_value,
    is_sweep_table,
    missing_required,
    parse_raw,
    parse_text,
    sweep_preview,
    to_toml_value,
)


class Color(enum.Enum):
    RED = 1
    GREEN = 2


@dataclass
class Sub:
    a: float
    b: float = 2.0


@dataclass
class Fake:
    gmos_id: str  # required (no default)
    flag: bool = False
    count: int = 3
    level: float = 1e-4
    name: str = "x"
    color: Color = Color.RED
    maybe_color: Color | None = None
    values: list[float] = field(default_factory=lambda: [1.0, 2.0])
    frequencies: list[float] | None = None
    tags: list[str] = field(default_factory=list)
    sub: Sub | None = None
    weird: dict[str, int] = field(default_factory=dict)
    scale: str = "linear"


def _specs(**kw):
    return {
        s.name: s
        for s in describe(
            Fake,
            sweep_fields=("frequencies", "values"),
            nested_fields={"sub": Sub},
            **kw,
        )
    }


def test_kinds():
    s = _specs()
    assert s["flag"].kind is Kind.BOOL
    assert s["count"].kind is Kind.INT
    assert s["level"].kind is Kind.FLOAT
    assert s["name"].kind is Kind.STR
    assert s["color"].kind is Kind.ENUM and s["color"].enum_cls is Color
    assert s["maybe_color"].kind is Kind.ENUM and s["maybe_color"].optional
    assert s["values"].kind is Kind.LIST and s["values"].sweepable
    assert s["frequencies"].optional and s["frequencies"].sweepable
    assert s["tags"].kind is Kind.LIST and not s["tags"].sweepable
    assert s["sub"].kind is Kind.NESTED and s["sub"].optional
    assert [n.name for n in s["sub"].nested] == ["a", "b"]
    assert s["sub"].nested[0].required


def test_unknown_type_falls_back_to_raw_with_warning():
    s = _specs()
    assert s["weird"].kind is Kind.RAW
    assert s["weird"].warning


def test_required_field_has_no_default():
    s = _specs()
    assert s["gmos_id"].required
    assert s["gmos_id"].default is MISSING
    assert s["gmos_id"].default_text() == "(required)"
    assert missing_required(list(s.values()), {}) == ["gmos_id"]
    assert missing_required(list(s.values()), {"gmos_id": "D1"}) == []


def test_defaults_and_default_text():
    s = _specs()
    assert s["values"].default == [1.0, 2.0]
    assert s["color"].default_text() == "RED"
    assert s["level"].default_text() == "0.0001"
    assert s["frequencies"].default_text() == "not set"


def test_forced_and_help():
    s = _specs(
        forced={"scale": "log"},
        help_texts={"experiment.count": "how many", "experiment.sub.a": "sub a"},
        help_prefix="experiment",
    )
    assert s["scale"].is_forced and s["scale"].forced == "log"
    assert not s["count"].is_forced
    assert s["count"].help == "how many"
    assert s["sub"].nested[0].help == "sub a"
    assert missing_required([s["scale"]], {}) == []


def test_to_toml_value():
    s = _specs()
    assert to_toml_value(s["color"], Color.GREEN) == "GREEN"
    assert to_toml_value(s["level"], 2) == 2.0
    assert to_toml_value(s["sub"], Sub(a=1.0)) == {"a": 1.0, "b": 2.0}
    assert to_toml_value(s["frequencies"], None) is None


def test_parse_and_format_round_trip():
    s = _specs()
    assert parse_text(s["level"], "1e-4") == 1e-4
    assert parse_text(s["count"], " 7 ") == 7
    assert parse_text(s["values"], "1, 2.5,3") == [1.0, 2.5, 3.0]
    assert parse_text(s["values"], "  ") == []
    assert parse_text(s["tags"], "a, b") == ["a", "b"]
    assert parse_text(s["weird"], "{ a = 1 }") == {"a": 1}
    assert format_value(s["values"], [2, 2.5]) == "2, 2.5"
    assert parse_text(s["values"], format_value(s["values"], [2, 2.5])) == [2, 2.5]
    assert format_value(s["weird"], {"a": 1}) == "{a = 1}"
    assert format_value(s["flag"], True) == "true"


def test_parse_errors():
    s = _specs()
    with pytest.raises(ParseError, match="level"):
        parse_text(s["level"], "abc")
    with pytest.raises(ParseError, match="count"):
        parse_text(s["count"], "1.5")
    with pytest.raises(ParseError):
        parse_text(s["values"], "1, x")
    with pytest.raises(ParseError):
        parse_raw("{ a = ")


def test_sweep_helpers():
    assert sweep_preview(1.0, 3.0, 3, "linear") == [1.0, 2.0, 3.0]
    assert sweep_preview(1.0, 3.0, 3, "reverse-linear") == [3.0, 2.0, 1.0]
    assert sweep_preview(1.0, 100.0, 3, "log") == [1.0, 10.0, 100.0]
    assert is_sweep_table({"start": 1, "stop": 2, "num": 3})
    assert not is_sweep_table([1, 2])


def test_every_real_config_class_is_described_without_raw_fields():
    sweep = registry.sweep_fields()
    nested = registry.nested_dataclass_fields()
    for info in registry.load_experiments().values():
        assert info.config_cls is not None
        for spec in describe(info.config_cls, sweep_fields=sweep, nested_fields=nested):
            assert spec.kind is not Kind.RAW, (info.name, spec.name)
    ate = describe(registry.ate_config_cls(), nested_fields=nested)
    assert {s.name for s in ate if s.kind is Kind.NESTED} == {"heater1", "heater3"}
