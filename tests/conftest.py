import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import netlab


@pytest.fixture(scope="session")
def inv():
    return netlab.load()


def lab_running(inv) -> bool:
    if not shutil.which("docker"):
        return False
    r = subprocess.run(["docker", "inspect", netlab.node_name(inv, "hq-r1")],
                       capture_output=True)
    return r.returncode == 0


def pytest_collection_modifyitems(config, items):
    inventory = netlab.load()
    if lab_running(inventory):
        return
    skip = pytest.mark.skip(reason="laboratorul nu rulează (make deploy)")
    for item in items:
        if "lab" in item.keywords:
            item.add_marker(skip)
