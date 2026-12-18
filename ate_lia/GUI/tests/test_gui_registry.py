"""registry: experiment list from main._EXPERIMENTS (no display, no instruments)."""

from ate_lia.GUI import registry


def test_every_cli_experiment_is_listed_in_order():
    experiments = registry.load_experiments()
    assert list(experiments) == list(registry.cli_module()._EXPERIMENTS)


def test_analysis_only_group():
    experiments = registry.load_experiments()
    groups = registry.grouped(experiments)
    analysis = {i.name for i in groups["analysis only (no instruments)"]}
    assert analysis == set(registry.ANALYSIS_ONLY)
    assert registry.ANALYSIS_ONLY <= set(experiments)
    assert all(i.touches_instruments for i in groups["drives instruments"])


def test_interactive_experiments_exist():
    experiments = registry.load_experiments()
    assert registry.INTERACTIVE <= set(experiments)
    assert experiments["lia_gas_response_interactive"].interactive
    assert not experiments["lia_snap_sweep"].interactive


def test_forced_fields_and_ctor_kwargs():
    experiments = registry.load_experiments()
    assert experiments["IV-voltage-log"].forced == {"scale": "log"}
    assert experiments["lia_snap_sweep"].ctor_kwargs == {"mode": "snap_sweep"}


def test_descriptions_are_first_paragraphs():
    experiments = registry.load_experiments()
    for info in experiments.values():
        assert info.description
        assert "\n" not in info.description
    assert experiments["operating_point_sweep"].description.startswith("Locate")


def test_first_paragraph():
    assert registry.first_paragraph(None) == ""
    doc = """Line one
        continues here.

        Second paragraph.
    """
    assert registry.first_paragraph(doc) == "Line one continues here."


def test_default_config_path_prefers_working_copy(tmp_path):
    assert registry.default_config_path("x", tmp_path) is None
    (tmp_path / "x.example.toml").write_text("")
    assert registry.default_config_path("x", tmp_path) == tmp_path / "x.example.toml"
    (tmp_path / "x.toml").write_text("")
    assert registry.default_config_path("x", tmp_path) == tmp_path / "x.toml"


def test_configs_dir_option(tmp_path):
    (tmp_path / "noise_spectrum.example.toml").write_text("[ate]\n")
    experiments = registry.load_experiments(tmp_path)
    assert experiments["noise_spectrum"].default_config_path == (
        tmp_path / "noise_spectrum.example.toml"
    )
    assert experiments["lia_snap_sweep"].default_config_path is None


def test_result_folder_field():
    experiments = registry.load_experiments()
    assert experiments["noise_spectrum"].result_folder_field == "session_folder"
    assert experiments["lia_snap_sweep"].result_folder_field == "sweep_folder"
    assert experiments["lia_snap_only"].result_folder_field is None
    assert experiments["lia_readout"].result_folder_field is None
    assert experiments["IV-voltage-lin"].result_folder_field is None
