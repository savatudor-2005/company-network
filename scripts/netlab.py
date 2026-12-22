from __future__ import annotations

import ipaddress
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
INVENTORY = ROOT / "inventory" / "network.yaml"


def load(path: Path = INVENTORY) -> dict:
    with open(path, encoding="utf-8") as f:
        inv = yaml.safe_load(f)
    validate(inv)
    return inv


def validate(inv: dict) -> None:
    seen: list[ipaddress.IPv4Network] = []
    for site_id, site in inv["sites"].items():
        ids = [v["id"] for v in site["vlans"]]
        if len(ids) != len(set(ids)):
            raise ValueError(f"{site_id}: VLAN duplicat")
        for v in site["vlans"]:
            net = ipaddress.ip_network(v["subnet"])
            gw = ipaddress.ip_address(v["gateway"])
            if gw not in net:
                raise ValueError(f"{site_id} VLAN {v['id']}: gateway {gw} nu e în {net}")
            for other in seen:
                if net.overlaps(other):
                    raise ValueError(f"{net} se suprapune cu {other}")
            seen.append(net)
            if "dhcp" in v:
                lo, hi = v["dhcp"]
                if not (0 < lo <= hi < net.num_addresses - 1):
                    raise ValueError(f"{site_id} VLAN {v['id']}: interval DHCP invalid")
    for h in inv["hosts"]:
        vlan = vlan_of(inv, h)
        if "ip" in h and ipaddress.ip_interface(h["ip"]).ip not in ipaddress.ip_network(vlan["subnet"]):
            raise ValueError(f"{h['name']}: IP-ul nu e în subrețeaua VLAN-ului")


def vlan_of(inv: dict, host: dict) -> dict:
    for v in inv["sites"][host["site"]]["vlans"]:
        if v["id"] == host["vlan"]:
            return v
    raise ValueError(f"{host['name']}: VLAN {host['vlan']} nu există în {host['site']}")


def zone_of(inv: dict, host: dict) -> str:
    return vlan_of(inv, host)["zone"]


def zone_subnets(inv: dict, zone: str) -> list[str]:
    return [v["subnet"] for s in inv["sites"].values() for v in s["vlans"] if v["zone"] == zone]


def decide(inv: dict, src_zone: str, dst_zone: str) -> str:
    for rule in inv["policy"]:
        if rule["from"] in (src_zone, "any") and rule["to"] in (dst_zone, "any"):
            return rule["action"]
    return "deny"


def node_name(inv: dict, node: str) -> str:
    return f"clab-{inv['lab_name']}-{node}"
