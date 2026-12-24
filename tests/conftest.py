# START OF FILE tests/conftest.py
"""
Settings and folders of the test suite: the same on every machine, and nothing written into the repository.

Round 5w: the tests do not use the developer's own decision-model and text-tool-call settings.
settings are read from the developer's .env and config.yaml at import. With DECISION_MODELS_ENABLED=true in .env (the
two-device setup of 2026-11-30), every Guardian review in the tests first asked the real decision server: on 2026-12-01
test_round1s's Guardian status tests failed (the review was still waiting for that server when the test looked), and
on a machine without that .env they passed. Each test starts with decision models off and native tool calls only; a
test that needs them switches them on itself (monkeypatch), as test_round5t / 5u / 5v do.

Round 6i:
* The bootstrap agents come from config.yaml.example, not from the developer's config.yaml. That file is not in the
  repository: on a clean checkout seven tests (test_round2p / 2s / 2t / 3b) failed with "Bootstrap config for PM agent
  ('project_manager_agent') not found in settings", and only there.
* Each test has its own projects, sandboxes and data folders outside the repository, and the log goes to a temporary
  folder. One run of the suite had left five project folders, a log file and a shell home beside the real runs' ones.
"""
import copy
import itertools
import os
import shutil
import tempfile
from pathlib import Path

import pytest
import yaml

REPO = Path(__file__).resolve().parents[1]

# before any test module imports src.main, which opens its log file at import
_LOG_DIR = tempfile.mkdtemp(prefix="te_test_logs_")
os.environ["TE_LOG_DIR"] = _LOG_DIR

_EXAMPLE_AGENTS = yaml.safe_load((REPO / "config.yaml.example").read_text(encoding="utf-8"))["agents"]


def pytest_unconfigure(config):
    shutil.rmtree(_LOG_DIR, ignore_errors=True)


@pytest.fixture(scope="session")
def _framework_folders(tmp_path_factory):
    """The parent of the tests' folders, and a counter that names them (a test's own tmp_path stays empty)."""
    return tmp_path_factory.mktemp("framework"), itertools.count()


@pytest.fixture(autouse=True)
def _own_settings_and_folders(monkeypatch, _framework_folders):
    from src.agents import agent_lifecycle, core, performance_tracker, provider_key_manager
    from src.config.config_manager import config_manager
    from src.config.settings import settings
    from src.core import database_manager
    from src.llm_providers.decision_client import reset_decision_client
    from src.tools import project_management

    # Round 5w
    monkeypatch.setattr(settings, "DECISION_MODELS_ENABLED", False)
    monkeypatch.setattr(settings, "OLLAMA_TEXT_TOOL_CALLS", "off")
    reset_decision_client()

    # Round 6i: the agents of config.yaml.example
    monkeypatch.setattr(settings, "AGENT_CONFIGURATIONS", copy.deepcopy(_EXAMPLE_AGENTS))

    # Round 6i: folders outside the repository (created by whatever writes into them)
    parent, numbers = _framework_folders
    base = parent / f"test_{next(numbers)}"
    monkeypatch.setattr(settings, "PROJECTS_BASE_DIR", base / "projects")
    monkeypatch.setattr(settings, "SANDBOX_HOME_DIR", base / "sandboxes" / "_shell_home")
    for module in (core, agent_lifecycle, project_management):  # BASE_DIR / "sandboxes", BASE_DIR / "projects"
        monkeypatch.setattr(module, "BASE_DIR", base)
    monkeypatch.setattr(config_manager, "config_path", base / "config.yaml")
    monkeypatch.setattr(database_manager, "DB_FILE_PATH", base / "data" / "test.db")
    monkeypatch.setattr(database_manager.db_manager, "db_url", f"sqlite+aiosqlite:///{base / 'data' / 'test.db'}")
    monkeypatch.setattr(provider_key_manager, "QUARANTINE_FILE_PATH", base / "data" / "quarantine_state.json")
    monkeypatch.setattr(performance_tracker.ModelPerformanceTracker.__init__, "__defaults__",
                        (base / "data" / "model_performance_metrics.json",))
    yield
    reset_decision_client()

# END OF FILE tests/conftest.py
