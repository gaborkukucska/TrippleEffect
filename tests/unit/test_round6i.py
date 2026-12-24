# START OF FILE tests/unit/test_round6i.py
"""
Round 6i (code review of 2026-12-21): what only a fresh install or a clean checkout showed.

1. A fresh install resolved 'openai' to 3.x, which uses httpx2 and refused the httpx.Timeout the provider passed: the
   OpenAI and vLLM providers raised in __init__. openai.Timeout is the class of whichever library the installed openai uses.
2. config.yaml left the repository on 2026-12-01 and nothing created it: a new installation had no bootstrap agent at
   all. setup.sh and run.sh copy config.yaml.example when it is missing, and never touch an existing one.
3. The tests use config.yaml.example's agents and write outside the repository (tests/conftest.py).
"""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]


# ======================================================================================== 1. the client's timeout
def test_openai_and_vllm_clients_start_with_the_long_timeout():
    from src.llm_providers.openai_provider import OpenAIProvider
    from src.llm_providers.vllm_provider import VllmProvider
    for provider in (OpenAIProvider(api_key="sk-test"), VllmProvider(api_key="none", base_url="http://127.0.0.1:1/v1")):
        timeout = provider._openai_client.timeout
        assert (timeout.read, timeout.connect) == (1200.0, 15.0), type(provider).__name__


def test_a_given_timeout_is_kept():
    from src.llm_providers.openai_provider import OpenAIProvider
    assert OpenAIProvider(api_key="sk-test", timeout=30.0)._openai_client.timeout == 30.0


def test_the_framework_does_not_import_httpx():
    # openai 1-2 use httpx, openai 3 httpx2: an object of the wrong one is refused
    for path in (REPO / "src").rglob("*.py"):
        assert not re.search(r"^\s*(import|from) httpx", path.read_text(encoding="utf-8"), re.M), path


# ======================================================================================== 2. config.yaml
def _config_step(script: str) -> str:
    """The 'create config.yaml' block of a script, up to its closing 'fi'."""
    text = (REPO / script).read_text(encoding="utf-8")
    match = re.search(r'^if \[ ! -f "config\.yaml" \].*?^fi$', text, re.M | re.S)
    assert match, script
    return match.group(0)


@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
@pytest.mark.parametrize("script", ["setup.sh", "run.sh"])
def test_a_missing_config_yaml_is_created_and_an_own_one_is_kept(script, tmp_path):
    step = _config_step(script)
    subprocess.run(["bash", "-c", step], cwd=tmp_path, check=True)
    assert not (tmp_path / "config.yaml").exists()          # no example: nothing to copy, no error
    (tmp_path / "config.yaml.example").write_text("agents: []\n", encoding="utf-8")
    subprocess.run(["bash", "-c", step], cwd=tmp_path, check=True)
    assert (tmp_path / "config.yaml").read_text(encoding="utf-8") == "agents: []\n"
    (tmp_path / "config.yaml").write_text("agents: [mine]\n", encoding="utf-8")
    subprocess.run(["bash", "-c", step], cwd=tmp_path, check=True)
    assert (tmp_path / "config.yaml").read_text(encoding="utf-8") == "agents: [mine]\n"


def test_run_sh_creates_it_before_the_program_starts():
    text = (REPO / "run.sh").read_text(encoding="utf-8")
    assert text.index('if [ ! -f "config.yaml" ]') < text.index("-m src.main")


# ======================================================================================== 3. the suite's own settings
def test_the_bootstrap_agents_are_the_examples():
    from src.config.settings import settings
    ids = [agent["agent_id"] for agent in settings.AGENT_CONFIGURATIONS]
    assert ids == ["admin_ai", "constitutional_guardian_ai", "project_manager_agent"]
    assert settings.get_agent_config_by_id("project_manager_agent")["agent_type"] == "pm"


def test_nothing_the_tests_write_goes_into_the_repository():
    from src.agents import agent_lifecycle, core, provider_key_manager
    from src.agents.performance_tracker import ModelPerformanceTracker
    from src.config.config_manager import config_manager
    from src.config.settings import settings
    from src.core import database_manager
    from src.main import LOG_DIR
    from src.tools import project_management, system_help
    from src.tools.sandbox_runner import default_sandbox_home
    folders = {
        "projects": settings.PROJECTS_BASE_DIR, "shell home": default_sandbox_home(), "sandboxes": core.BASE_DIR,
        "main sandbox": agent_lifecycle.BASE_DIR, "task data": project_management.BASE_DIR, "logs": LOG_DIR,
        "log search": system_help.LOGS_DIRECTORY, "config.yaml": config_manager.config_path,
        "keys": provider_key_manager.QUARANTINE_FILE_PATH, "metrics": ModelPerformanceTracker().metrics_file,
        "database": database_manager.DB_FILE_PATH,
    }
    for name, path in folders.items():
        assert REPO not in Path(path).resolve().parents and Path(path).resolve() != REPO, (name, path)
    assert str(database_manager.DB_FILE_PATH) in database_manager.db_manager.db_url


def test_each_test_has_its_own_folders(tmp_path):
    from src.config.settings import settings
    assert not settings.PROJECTS_BASE_DIR.exists()
    assert list(tmp_path.iterdir()) == []      # a test's own tmp_path is left alone

# END OF FILE tests/unit/test_round6i.py
