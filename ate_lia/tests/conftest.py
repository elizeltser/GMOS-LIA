"""
Shared test fixtures for ate_lia/tests.

Every test runs with the working directory set to its own ``tmp_path``. Setups
and ``OperatingPointSession`` create ``Results/...`` and ``Plots/...`` folders
relative to the working directory, so without this the test suite would leave
folders in the real repository ``Results/``.

The fixtures below also keep the tests away from real instruments: a real
``pyvisa.ResourceManager`` refuses to open any resource during a test, and the
module-level MCP server session is dropped after each test so that the server's
``atexit`` shutdown hook (which de-energizes the instruments) has nothing to
close when the test process exits.
"""

import sys

import pyvisa
import pytest


@pytest.fixture(autouse=True)
def _run_in_tmp_path(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)


@pytest.fixture(autouse=True)
def _no_real_visa_resources(monkeypatch):
    def _refuse(self, resource_name, *args, **kwargs):
        raise RuntimeError(
            f"test tried to open the real VISA resource {resource_name!r}; "
            "inject a fake instrument instead"
        )

    monkeypatch.setattr(pyvisa.ResourceManager, "open_resource", _refuse)


@pytest.fixture(autouse=True)
def _drop_mcp_server_session():
    yield
    server = sys.modules.get("mcp_server.server")
    if server is not None:
        server._session = None  # type: ignore[attr-defined]
