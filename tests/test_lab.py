import ipaddress
import re
import subprocess
import time

import pytest

import netlab

pytestmark = pytest.mark.lab


def sh(inv, node: str, cmd: str, check: bool = False) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", "exec", netlab.node_name(inv, node), "sh", "-c", cmd],
                          capture_output=True, text=True, check=check)


def host_ip(inv, host: dict) -> str:
    if "ip" in host:
        return str(ipaddress.ip_interface(host["ip"]).ip)
    out = sh(inv, host["name"], "ip -4 -o addr show dev eth1").stdout
    m = re.search(r"inet (\S+)/", out)
    assert m, f"{host['name']} nu are adresă IP pe eth1 (DHCP?)"
    return m.group(1)


def ping(inv, node: str, ip: str) -> bool:
    return sh(inv, node, f"ping -c 2 -W 1 {ip}").returncode == 0


def wait_for(inv, node: str, cmd: str, text: str, timeout: int = 60) -> str:
    deadline = time.time() + timeout
    while True:
        r = sh(inv, node, cmd)
        out = r.stdout + r.stderr
        if text in out.lower() or time.time() > deadline:
            return out
        time.sleep(3)


def test_ospf_vecini_full(inv):
    out = wait_for(inv, "hq-r1", "vtysh -c 'show ip ospf neighbor'", "full")
    assert "full" in out.lower(), out


def test_filiala_primeste_ruta_implicita_prin_ospf(inv):
    out = wait_for(inv, "br-r1", "vtysh -c 'show ip route 0.0.0.0/0'", "ospf")
    assert "ospf" in out.lower(), out


@pytest.mark.parametrize("host", [h for h in netlab.load()["hosts"] if "ip" not in h],
                         ids=lambda h: h["name"])
def test_dhcp_adresa_din_vlanul_corect(inv, host):
    ip = ipaddress.ip_address(host_ip(inv, host))
    vlan = netlab.vlan_of(inv, host)
    lo, hi = vlan["dhcp"]
    net = ipaddress.ip_network(vlan["subnet"])
    assert net[lo] <= ip <= net[hi]


def pairs():
    inv = netlab.load()
    hosts = inv["hosts"]
    inet = {"name": inv["internet"]["server"]["name"], "ip": inv["internet"]["server"]["ip"]}
    for src in hosts:
        for dst in hosts + [inet]:
            if src is dst or (src["site"], src["vlan"]) == (dst.get("site"), dst.get("vlan")):
                continue
            yield pytest.param(src, dst, id=f"{src['name']}->{dst['name']}")


@pytest.mark.parametrize("src,dst", list(pairs()))
def test_politica_de_acces(inv, src, dst):
    dst_zone = netlab.zone_of(inv, dst) if "site" in dst else "internet"
    expected = netlab.decide(inv, netlab.zone_of(inv, src), dst_zone)
    target = host_ip(inv, dst) if "site" in dst else str(ipaddress.ip_interface(dst["ip"]).ip)
    ok = ping(inv, src["name"], target)
    assert ok == (expected == "allow"), (
        f"{src['name']} -> {dst['name']} ({target}): așteptat {expected}, "
        f"{'a trecut' if ok else 'a fost blocat'}")


def test_internetul_nu_ajunge_in_interior(inv):
    server = next(h for h in inv["hosts"] if h["name"] == "hq-srv1")
    assert not ping(inv, inv["internet"]["server"]["name"], host_ip(inv, server))


def test_nat_internetul_vede_adresa_publica(inv):
    out = sh(inv, "isp-r1", "ip route").stdout
    assert "10." not in out
    assert ping(inv, "hq-it1", str(ipaddress.ip_interface(inv["internet"]["server"]["ip"]).ip))
