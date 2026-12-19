"""
Parametrized tests for OperatingPointSweep.
"""

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'python', 'sources'))

from config import OperatingPointSweepConfig
from setups.operating_point_sweep import OperatingPointSweep


def test_operating_point_sweep_config_defaults():
    sweep = OperatingPointSweep()
    assert sweep.config.heater_voltages == [2.5, 2.7, 3.0]
    assert sweep.config.lia_offsets == [0.8, 0.9, 1.0]
    assert len(sweep.config.scu_voltages) == 20


def test_operating_point_sweep_custom_config():
    cfg = OperatingPointSweepConfig(
        heater_voltages=[2.5],
        lia_offsets=[0.9],
        scu_voltages=[0.1, 0.2, 0.3],
        plot_offset_value=0.9,
    )
    sweep = OperatingPointSweep(config=cfg)
    assert sweep.config.heater_voltages == [2.5]
    assert sweep.config.scu_voltages == [0.1, 0.2, 0.3]
    assert sweep.config.plot_offset_value == 0.9



@pytest.mark.parametrize("pair", ["1-4", "2-5", "3-6"])
def test_selected_transistors_valid(pair):
    cfg = OperatingPointSweepConfig(selected_transistors=pair)
    assert cfg.selected_transistors == pair


@pytest.mark.parametrize("pair", ["1-2", "4-1", "14", "", "1 - 4"])
def test_selected_transistors_invalid(pair):
    with pytest.raises(ValueError):
        OperatingPointSweepConfig(selected_transistors=pair)


def test_amplitude_defaults_to_zero():
    assert OperatingPointSweepConfig().amplitude == 0.0


def test_device_info_required():
    sweep = OperatingPointSweep(config=OperatingPointSweepConfig(gmos_id="A7"))
    with pytest.raises(ValueError, match="selected_transistors"):
        sweep._check_device_info()


def test_config_rows_contain_device_info():
    cfg = OperatingPointSweepConfig(gmos_id="A7", selected_transistors="2-5",
                                    gas_bottle="100", scu_voltages=[0.5, 1.0])
    rows = dict(r for r in OperatingPointSweep(config=cfg).config_rows()[1:])
    assert rows["gmos_id"] == "A7"
    assert rows["selected_transistors"] == "2-5"
    assert rows["gas_bottle"] == "100"
    assert rows["scu_voltages"] == "0.5;1"
    assert rows["sensitivity"] == "MV500"


def test_noise_spectrum_config_has_device_info():
    from config import NoiseSpectrumConfig, config_rows

    cfg = NoiseSpectrumConfig(gmos_id="A7", selected_transistors="3-6",
                              amplifier_filter="bypass")
    rows = dict(r for r in config_rows(cfg)[1:])
    assert rows["selected_transistors"] == "3-6"
    assert rows["amplifier_filter"] == "bypass"
    with pytest.raises(ValueError):
        NoiseSpectrumConfig(selected_transistors="1-5")
    with pytest.raises(ValueError, match="gmos_id"):
        NoiseSpectrumConfig().require_device_info("NoiseSpectrumSetup")
