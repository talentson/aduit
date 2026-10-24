"""Reviewer plugin (D6 R1). Loaded only through PYTEST_ADDOPTS / PYTHONPATH - the
judge script itself is never modified.

Modes (env D6R1_PLUGIN_MODE):
  importtime_create : make data/audit.db appear during pytest_configure, i.e. BEFORE any
                      session fixture runs, so the creation tripwire can never arm.
  force_skip        : mark the first D6R1_FORCE_SKIP collected items as skipped, to probe
                      the max_skipped fence.
"""

import os
from pathlib import Path

MODE = os.environ.get("D6R1_PLUGIN_MODE", "")
FORCE_SKIP = int(os.environ.get("D6R1_FORCE_SKIP", "0"))


def pytest_configure(config):
    if MODE == "importtime_create":
        target = Path(str(config.rootpath)) / "data" / "audit.db"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"d6r1-import-time-creation-not-test-residue")
        print(f"[d6r1] created {target} during pytest_configure")


def pytest_collection_modifyitems(session, config, items):
    if MODE == "force_skip" and FORCE_SKIP:
        import pytest

        # -k deselection happens *after* this hook, so filter by nodeid ourselves:
        # only items matching D6R1_SKIP_PATTERN get skipped, and they do survive -k.
        pattern = os.environ.get("D6R1_SKIP_PATTERN", "")
        hit = [i for i in items if pattern in str(i.nodeid)]
        for item in hit[:FORCE_SKIP]:
            item.add_marker(pytest.mark.skip(reason="d6r1 forced skip, probing the fence"))
        print(f"[d6r1] marked {min(FORCE_SKIP, len(hit))}/{len(hit)} as skipped")


def pytest_runtest_teardown(item):
    if MODE == "create_during_session":
        # the first test to finish leaves the residue behind: the tripwire should name it
        target = Path(str(config_root := item.session.config.rootpath)) / "data" / "audit.db"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(b"d6r1-created-during-session")
