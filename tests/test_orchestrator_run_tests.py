"""run_tests.sh from the dev-intelligence-orchestrator skill reports the real verdict.

Runs the script on throwaway pytest projects; mcp-prompts points at a closed port, so the
learning steps degrade without network access.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / ".claude/skills/dev-intelligence-orchestrator/scripts/run_tests.sh"
pytestmark = pytest.mark.skipif(not shutil.which("jq"), reason="run_tests.sh needs jq")


def run(tmp_path: Path, files: dict[str, str]) -> tuple[int, dict]:
    for name, body in files.items():
        (tmp_path / name).write_text(body)
    env = {**os.environ, "MCP_PROMPTS_URL": "http://127.0.0.1:9"}
    proc = subprocess.run(["bash", str(SCRIPT), str(tmp_path), "", "false"], capture_output=True, text=True,
                          env=env, timeout=120, check=False)
    return proc.returncode, json.loads(proc.stdout)


def test_passing_suite_succeeds(tmp_path):
    code, res = run(tmp_path, {"test_ok.py": "def test_a():\n    pass\n\ndef test_b():\n    pass\n"})
    assert code == 0 and res["success"] is True
    assert res["summary"] == {"passed": 2, "failed": 0, "skipped": 0, "errors": 0, "total": 2}


def test_one_failure_fails_the_run(tmp_path):
    code, res = run(tmp_path, {"test_mix.py": "def test_ok():\n    pass\n\ndef test_bad():\n    assert 1 == 2\n"})
    assert code == 1 and res["success"] is False and res["exit_code"] == 1
    assert res["summary"]["passed"] == 1 and res["summary"]["failed"] == 1
    assert [t["test"] for t in res["failed_tests"]] == ["test_mix.py::test_bad"]


def test_errors_classes_and_parameters_are_reported(tmp_path):
    code, res = run(tmp_path, {
        "test_cls.py": ("import pytest\n\nclass TestX:\n    @pytest.mark.parametrize('n', [1, 2])\n"
                        "    def test_n(self, n):\n        assert n == 1\n\n"
                        "@pytest.fixture\ndef broken():\n    raise RuntimeError('setup')\n\n"
                        "def test_err(broken):\n    pass\n\n"
                        "@pytest.mark.skip\ndef test_skip():\n    pass\n"),
    })
    assert code == 1 and res["success"] is False
    assert res["summary"] == {"passed": 1, "failed": 1, "skipped": 1, "errors": 1, "total": 4}
    outcomes = {t["test"]: t["outcome"] for t in res["failed_tests"]}
    assert outcomes == {"test_cls.py::TestX::test_n[2]": "failed", "test_cls.py::test_err": "error"}


def test_nothing_collected_is_not_success(tmp_path):
    code, res = run(tmp_path, {"test_empty.py": "x = 1\n"})
    assert code == 1 and res["success"] is False and res["exit_code"] == 5
