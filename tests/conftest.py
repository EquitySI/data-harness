import pytest

import data_harness.store as store
import data_harness.validate as validate


@pytest.fixture()
def lake(tmp_path, monkeypatch):
    """An empty temporary lake: every table path resolves under tmp_path."""
    monkeypatch.setattr(store, "DATA_DIR", tmp_path)
    monkeypatch.setattr(validate, "DATA_DIR", tmp_path)
    return tmp_path
