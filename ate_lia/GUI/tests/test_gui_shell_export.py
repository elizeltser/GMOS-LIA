"""shell_export: command shared with the runner, run_experiment.sh blocks.

The script is a realistic copy written to tmp_path; the real run_experiment.sh
is never touched.
"""

import os
import shlex
import stat
from datetime import datetime
from pathlib import Path

from ate_lia.GUI.shell_export import (
    append_block,
    build_block,
    build_command,
    command_string,
    comment_out_active,
    repo_relative,
)

SCRIPT = """\
#!/usr/bin/env bash
set -euo pipefail

PYTHON=".venv/bin/python"
CLI="ate_lia/sources/main.py"
export PYVISA_LIBRARY=@py


# --- LIA snap frequency sweep ---
# SWEEP_CONFIG="ate_lia/configs/lia_snap_sweep.toml"
# echo "Running lia_snap_sweep into Results/LIAMeasurementSetup/$SWEEP_FOLDER ..."
# "$PYTHON" "$CLI" --experiment lia_snap_sweep --config "$SWEEP_CONFIG"

# --- Gas-response test, unlimited marks ---
echo "Running lia_gas_response_interactive ..."
"$PYTHON" "$CLI" --experiment lia_gas_response_interactive --config ate_lia/configs/lia_gas_response_interactive.example.toml

# --- Per-transistor VGS characterization ---
# echo "Running transistor_characterization ..."
# "$PYTHON" ate_lia/sources/transistor_characterization.py \\
#     --vdd-voltages 3.1 3.3

  echo "Running indented ..."
  "$PYTHON" ate_lia/sources/transistor_characterization.py \\
      --vdd-voltages 3.1 3.3 \\
      --heater-voltages 2.80

# --- Heater resistance ---
# echo "Running heater_resistance ..."
# "$PYTHON" "$CLI" --experiment heater_resistance --config ate_lia/configs/heater_resistance.example.toml

echo "Done."
"""  # noqa: E501

NOW = datetime(2026, 12, 19, 12, 0)


def test_build_command_relative_paths(tmp_path):
    cfg = tmp_path / "ate_lia" / "configs" / "x.toml"
    cmd = build_command("noise_spectrum", cfg, "run 1", repo_root=tmp_path)
    assert cmd == [
        ".venv/bin/python",
        "ate_lia/sources/main.py",
        "--experiment",
        "noise_spectrum",
        "--config",
        "ate_lia/configs/x.toml",
        "--output-name",
        "run 1",
    ]
    assert command_string(cmd).startswith("PYVISA_LIBRARY=@py .venv/bin/python ")
    assert "'run 1'" in command_string(cmd)
    assert build_command("a", None, None, repo_root=tmp_path)[2:] == [
        "--experiment",
        "a",
    ]


def test_repo_relative_outside_repo(tmp_path):
    other = tmp_path.parent / "elsewhere.toml"
    assert repo_relative(other, tmp_path) == str(other)
    assert repo_relative("ate_lia/configs/a.toml", tmp_path) == "ate_lia/configs/a.toml"


def test_build_block():
    block = build_block(
        "noise_spectrum",
        Path("/r/ate_lia/configs/n s.toml"),
        "x",
        description="Noise",
        repo_root=Path("/r"),
        now=NOW,
    )
    lines = block.splitlines()
    assert lines[0].startswith("# --- noise_spectrum: Noise (exported")
    assert lines[0].endswith("---")
    assert lines[1] == 'echo "Running noise_spectrum ..."'
    assert lines[2] == (
        '"$PYTHON" "$CLI" --experiment noise_spectrum '
        "--config 'ate_lia/configs/n s.toml' --output-name x"
    )
    # The block's arguments are those of the runner command.
    cmd = build_command(
        "noise_spectrum", Path("/r/ate_lia/configs/n s.toml"), "x", repo_root=Path("/r")
    )
    assert shlex.split(lines[2])[2:] == cmd[2:]


def test_comment_out_active():
    lines = SCRIPT.splitlines(keepends=True)
    out, insert_at = comment_out_active(lines)
    text = "".join(out)
    assert '# echo "Running lia_gas_response_interactive ..."' in text
    assert '# "$PYTHON" "$CLI" --experiment lia_gas_response_interactive' in text
    assert '  # echo "Running indented ..."' in text
    assert '  # "$PYTHON" ate_lia/sources/transistor_characterization.py \\' in text
    assert "      # --vdd-voltages 3.1 3.3 \\" in text
    assert "      # --heater-voltages 2.80" in text
    # Already commented lines and settings unchanged.
    assert '# # "$PYTHON"' not in text
    assert 'PYTHON=".venv/bin/python"' in text
    assert "export PYVISA_LIBRARY=@py" in text
    # Closing echo kept active and below the insertion point.
    assert out[-1] == 'echo "Done."\n'
    assert insert_at <= len(out) - 1
    assert all(not ln.strip() for ln in out[insert_at:-1])


def test_append_block_backup_and_one_active_experiment(tmp_path):
    script = tmp_path / "run_experiment.sh"
    script.write_text(SCRIPT)
    os.chmod(script, 0o755)
    block = build_block(
        "noise_spectrum",
        "ate_lia/configs/noise_spectrum.toml",
        None,
        repo_root=tmp_path,
        now=NOW,
    )
    backup = append_block(script, block)
    assert backup == tmp_path / "run_experiment.sh.bak"
    assert backup.read_text() == SCRIPT
    text = script.read_text()
    active = [
        ln for ln in text.splitlines() if ln.lstrip().startswith(('"$PYTHON"', "echo"))
    ]
    assert active == [
        'echo "Running noise_spectrum ..."',
        '"$PYTHON" "$CLI" --experiment noise_spectrum '
        "--config ate_lia/configs/noise_spectrum.toml",
        'echo "Done."',
    ]
    assert text.endswith('echo "Done."\n')
    assert block in text
    assert stat.S_IMODE(os.stat(script).st_mode) == 0o755
    # Appending again keeps exactly one active experiment.
    append_block(script, build_block("heater_resistance", None, None, now=NOW))
    active = [
        ln for ln in script.read_text().splitlines() if ln.startswith('"$PYTHON"')
    ]
    assert active == ['"$PYTHON" "$CLI" --experiment heater_resistance']


def test_append_block_script_without_done(tmp_path):
    script = tmp_path / "run_experiment.sh"
    script.write_text('PYTHON=x\n"$PYTHON" "$CLI" --experiment a')
    append_block(script, build_block("b", None, None, now=NOW))
    lines = script.read_text().splitlines()
    assert lines[1] == '# "$PYTHON" "$CLI" --experiment a'
    assert lines[-1] == '"$PYTHON" "$CLI" --experiment b'
