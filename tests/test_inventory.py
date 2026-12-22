import copy
import subprocess
import sys

import pytest

import netlab


def test_inventarul_este_valid(inv):
    netlab.validate(inv)


def test_subretele_suprapuse_sunt_respinse(inv):
    bad = copy.deepcopy(inv)
    bad["sites"]["branch"]["vlans"][0]["subnet"] = "10.10.10.0/24"
    bad["sites"]["branch"]["vlans"][0]["gateway"] = "10.10.10.1"
    with pytest.raises(ValueError, match="suprapune"):
        netlab.validate(bad)


@pytest.mark.parametrize("src,dst,expected", [
    ("guest", "servers", "deny"),
    ("guest", "staff", "deny"),
    ("guest", "internet", "allow"),
    ("staff", "servers", "allow"),
    ("internet", "servers", "deny"),
    ("servers", "guest", "deny"),
])
def test_politica(inv, src, dst, expected):
    assert netlab.decide(inv, src, dst) == expected


def test_generatorul_ruleaza():
    subprocess.run([sys.executable, str(netlab.ROOT / "scripts" / "generate.py")], check=True)
    hq = (netlab.ROOT / "clab" / "configs" / "hq-r1" / "setup.sh").read_text()
    assert "MASQUERADE" in hq
    assert "-i eth1.99 -s 10.10.99.0/24 -d 10.10.30.0/24 -j DROP" in hq
