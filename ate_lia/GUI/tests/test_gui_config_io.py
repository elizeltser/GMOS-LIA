"""config_io: TOML read / merge / write with comments kept, validation, help texts.

Real example configs are only read; every write goes to tmp_path.
"""

import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest

from ate_lia.GUI import registry
from ate_lia.GUI.config_io import (
    ConfigDocument,
    build_configs,
    fields_named_in,
    read_help_texts,
    validate_text,
)
from ate_lia.GUI.registry import ExperimentInfo
from ate_lia.GUI.schema import Kind, describe, format_value, parse_text

REPO = Path(__file__).resolve().parents[3]
CONFIGS = REPO / "ate_lia" / "configs"
MASTER_CONFIGS = REPO / "configs_master"

EXPERIMENTS = registry.load_experiments()


def _experiment_for(path: Path) -> ExperimentInfo:
    stem = path.name.removesuffix(".toml").removesuffix(".example")
    matches = [n for n in EXPERIMENTS if stem == n or stem.startswith(n + "_")]
    assert matches, f"no experiment for {path.name}"
    return EXPERIMENTS[max(matches, key=len)]


def _specs(info: ExperimentInfo):
    assert info.config_cls is not None
    exp = describe(
        info.config_cls,
        forced=info.forced,
        sweep_fields=registry.sweep_fields(),
        nested_fields=registry.nested_dataclass_fields(),
    )
    ate = describe(
        registry.ate_config_cls(), nested_fields=registry.nested_dataclass_fields()
    )
    return exp, ate


def _through_widgets(spec, value):
    """What the form gives back for an unedited value (text kinds re-parsed)."""
    if spec.kind in (Kind.INT, Kind.FLOAT, Kind.STR, Kind.RAW) or (
        spec.kind is Kind.LIST and isinstance(value, list)
    ):
        return parse_text(spec, format_value(spec, value))
    return value


def _resave_unchanged(doc: ConfigDocument, info: ExperimentInfo) -> None:
    exp_specs, ate_specs = _specs(info)
    for table, specs in (("experiment", exp_specs), ("ate", ate_specs)):
        current = doc.table_values(table)
        by_name = {s.name: s for s in specs}
        values = {
            k: _through_widgets(by_name[k], v)
            for k, v in current.items()
            if k in by_name and not by_name[k].is_forced
        }
        known = [s.name for s in specs if not s.is_forced]
        doc.set_table_values(table, values, known)


def _round_trip(src: Path, tmp_path: Path) -> None:
    info = _experiment_for(src)
    copy = tmp_path / src.name
    shutil.copyfile(src, copy)
    before_bytes = copy.read_bytes()
    before = build_configs(copy, info)

    doc = ConfigDocument.load(copy)
    assert doc.dumps() == before_bytes.decode()
    _resave_unchanged(doc, info)
    assert not doc.modified
    doc.save()
    assert copy.read_bytes() == before_bytes
    assert build_configs(copy, info) == before


@pytest.mark.parametrize("path", sorted(CONFIGS.glob("*.toml")), ids=lambda p: p.name)
def test_round_trip_branch_configs(path, tmp_path):
    _round_trip(path, tmp_path)


MASTER_FILES = sorted(MASTER_CONFIGS.glob("*.toml")) if MASTER_CONFIGS.is_dir() else []


@pytest.mark.parametrize("path", MASTER_FILES, ids=lambda p: p.name)
def test_round_trip_master_configs(path, tmp_path):
    """Copies of the master checkout's configs (read-only symlink). A file that
    uses fields this branch's config.py does not know yet is expected to fail
    to load here: skipped, not failed."""
    info = _experiment_for(path)
    copy = tmp_path / path.name
    shutil.copyfile(path, copy)
    # Pure TOML round trip holds for every file, known fields or not.
    assert ConfigDocument.load(copy).dumps().encode() == copy.read_bytes()
    try:
        build_configs(copy, info)
    except TypeError as exc:
        if "unknown key" in str(exc):
            pytest.skip(f"master config ahead of this branch's config.py: {exc}")
        raise
    _round_trip(path, tmp_path)


SAMPLE = """\
# header comment

[ate]
debug_device_io = true

[ate.heater1]
voltage = 2.5
current = 0.5

[experiment]
# Help for settle,
# two lines.
settle = 30.0   # seconds
frequencies = [1.0, 2.0]
custom_unknown = 1
"""


def test_set_value_keeps_comments_and_order(tmp_path):
    doc = ConfigDocument(SAMPLE)
    doc.set_table_values(
        "experiment",
        {"settle": 45.0, "frequencies": [1.0, 2.0]},
        ["settle", "frequencies", "duration"],
    )
    text = doc.dumps()
    assert "settle = 45.0   # seconds" in text
    assert "# Help for settle,\n# two lines.\nsettle" in text
    assert "custom_unknown = 1" in text  # unknown keys are left alone
    assert "duration" not in text


def test_reset_to_default_removes_key():
    doc = ConfigDocument(SAMPLE)
    doc.set_table_values(
        "experiment", {"frequencies": [1.0, 2.0]}, ["settle", "frequencies"]
    )
    assert "settle" not in doc.table_values("experiment")
    assert "settle =" not in doc.dumps()


def test_sweep_table_and_back():
    doc = ConfigDocument(SAMPLE)
    sweep = {"start": 1.0, "stop": 10.0, "num": 3, "scale": "log"}
    doc.set_table_values(
        "experiment", {"settle": 30.0, "frequencies": sweep}, ["settle", "frequencies"]
    )
    assert "[experiment.frequencies]" in doc.dumps()
    assert doc.table_values("experiment")["frequencies"] == sweep
    doc2 = ConfigDocument(doc.dumps())
    doc2.set_table_values(
        "experiment", {"settle": 30.0, "frequencies": [5.0]}, ["settle", "frequencies"]
    )
    assert "[experiment.frequencies]" not in doc2.dumps()
    assert doc2.table_values("experiment")["frequencies"] == [5.0]
    assert doc2.table_values("experiment")["custom_unknown"] == 1


def test_nested_heater_edit_and_disable():
    doc = ConfigDocument(SAMPLE)
    known = ["debug_device_io", "heater1", "heater3"]
    doc.set_table_values(
        "ate",
        {
            "debug_device_io": True,
            "heater1": {"voltage": 2.7, "current": 0.5},
            "heater3": {"voltage": 2.5, "current": 0.4},
        },
        known,
    )
    ate = doc.table_values("ate")
    assert ate["heater1"] == {"voltage": 2.7, "current": 0.5}
    assert ate["heater3"] == {"voltage": 2.5, "current": 0.4}
    doc.set_table_values(
        "ate", {"debug_device_io": True, "heater3": ate["heater3"]}, known
    )
    assert "heater1" not in doc.table_values("ate")
    assert "[ate.heater1]" not in doc.dumps()


def test_new_document_and_missing_tables(tmp_path):
    doc = ConfigDocument("")
    doc.set_table_values("experiment", {"settle": 1.0}, ["settle"])
    doc.set_table_values("ate", {}, ["debug_device_io"])
    assert doc.table_values("experiment") == {"settle": 1.0}
    assert "ate" not in doc.doc
    path = doc.save(tmp_path / "sub" / "new.toml")
    assert path.read_text() == doc.dumps()
    assert ConfigDocument.new().table_values("ate") == {}


def test_unknown_keys():
    doc = ConfigDocument(SAMPLE)
    assert doc.unknown_keys("experiment", ["settle", "frequencies"]) == [
        "custom_unknown"
    ]


def test_help_texts():
    help_texts = read_help_texts(CONFIGS / "lia_snap_sweep.example.toml")
    assert "seconds to wait" in help_texts["experiment.settle"]
    assert help_texts["experiment.frequencies"].startswith("`frequencies` can be")
    assert read_help_texts(None) == {}


def test_help_texts_tables_and_nested(tmp_path):
    p = tmp_path / "x.toml"
    p.write_text(SAMPLE.replace("[ate.heater1]", "# heater help\n[ate.heater1]"))
    h = read_help_texts(p)
    assert h["experiment.settle"] == "Help for settle,\ntwo lines.\nseconds"
    assert h["ate.heater1"] == "heater help"
    assert "experiment.frequencies" not in h


# --- validation ------------------------------------------------------------------


def _info(name):
    return EXPERIMENTS[name]


def test_validate_ok_and_forced():
    info = _info("IV-voltage-log")
    exp, ate = _specs(info)
    r = validate_text(
        "[experiment]\nstart = 0.01\nscale = 'linear'\n",
        info,
        experiment_specs=exp,
        ate_specs=ate,
    )
    assert r.ok, r.message
    assert r.experiment_config.scale == "log"  # forced by the experiment name
    assert r.experiment_config.start == 0.01


def test_validate_unknown_key_names_field():
    info = _info("lia_snap_sweep")
    exp, ate = _specs(info)
    r = validate_text(
        "[experiment]\nsettel = 3.0\n", info, experiment_specs=exp, ate_specs=ate
    )
    assert not r.ok
    assert "unknown key" in r.message
    assert "settel" in r.message


def test_validate_bad_enum_names_field():
    info = _info("lia_snap_sweep")
    exp, ate = _specs(info)
    r = validate_text(
        '[experiment]\nsensitivity = "MV5000"\n',
        info,
        experiment_specs=exp,
        ate_specs=ate,
    )
    assert not r.ok
    assert r.fields == ["sensitivity"]


def test_validate_bad_sweep_and_syntax():
    info = _info("lia_snap_sweep")
    exp, ate = _specs(info)
    bad = (
        "[experiment.frequencies]\nstart = 1.0\nstop = 2.0\nnum = 3\nscale = 'cubic'\n"
    )
    r = validate_text(bad, info, experiment_specs=exp, ate_specs=ate)
    assert not r.ok and "scale" in r.message
    r = validate_text("[experiment\n", info)
    assert not r.ok and "syntax" in r.message


@dataclass
class _NeedsId:
    gmos_id: str
    settle: float = 1.0


def test_validate_required_field():
    base = _info("lia_digest_sweep")
    info = ExperimentInfo(**{**base.__dict__, "config_cls": _NeedsId, "forced": {}})
    exp = describe(_NeedsId)
    r = validate_text("[experiment]\nsettle = 2.0\n", info, experiment_specs=exp)
    assert not r.ok and r.fields == ["gmos_id"]
    # Filled in the form: the CLI's own path then decides. Today load_config
    # builds config_cls() first, so a no-default field still fails there; the
    # GUI reports exactly what the CLI would.
    r = validate_text('[experiment]\ngmos_id = "D1"\n', info, experiment_specs=exp)
    assert not r.ok and "gmos_id" in r.fields


def test_fields_named_in():
    assert fields_named_in(
        "LIASnapConfig: unknown key(s) ['settel']", ["settle", "settel"]
    ) == ["settel"]
    assert fields_named_in("bad v_scu1 value", ["v_scu1", "v_scu"]) == ["v_scu1"]
