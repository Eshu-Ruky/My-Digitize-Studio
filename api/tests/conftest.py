import json
import os
import sys
from pathlib import Path

import pytest

from app import config
from app.store import MemoryStore, set_store

HERE = Path(__file__).parent


@pytest.fixture
def settings(tmp_path, monkeypatch):
    monkeypatch.setenv("JOBS_ROOT", str(tmp_path / "jobs"))
    monkeypatch.setenv("CLI_BIN", str(HERE / "fake_cli.py"))
    monkeypatch.setenv("STRIPE_SECRET_KEY", "sk_test_dummy")
    monkeypatch.setenv("STRIPE_WEBHOOK_SECRET", "whsec_test_secret")
    monkeypatch.setenv("BRAND_NAME", "TEST BRAND")
    monkeypatch.setenv("FAKE_CLI_LOG", str(tmp_path / "calls.jsonl"))
    # Tests run with normal pricing; the "everything free" testing switch has its own tests.
    table = json.loads((config.REPO_ROOT / "shared" / "pricing.json").read_text())
    table["everything_free"] = False
    (tmp_path / "pricing.json").write_text(json.dumps(table))
    monkeypatch.setenv("PRICING_FILE", str(tmp_path / "pricing.json"))
    config.get_settings.cache_clear()
    yield config.get_settings()
    config.get_settings.cache_clear()


@pytest.fixture
def store():
    s = MemoryStore()
    set_store(s)
    yield s
    set_store(None)


def cli_calls(tmp_path):
    import json
    f = tmp_path / "calls.jsonl"
    return [json.loads(line) for line in f.read_text().splitlines()] if f.exists() else []
