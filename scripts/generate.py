#!/usr/bin/env python3
from __future__ import annotations

import ipaddress
import shutil
import sys

from jinja2 import Environment, FileSystemLoader, StrictUndefined

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import netlab

OUT = netlab.ROOT / "clab"
env = Environment(
    loader=FileSystemLoader(netlab.ROOT / "templates"),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
    keep_trailing_newline=True,
)


def write(node: str, filename: str, template: str, **ctx) -> None:
    path = OUT / "configs" / node / filename
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(env.get_template(template).render(**ctx), encoding="utf-8")


def firewall_rules(inv: dict, site: dict, wan_ifs: list[str]) -> list[dict]:
    rules = []
    local = site["vlans"]
    zones = {v["zone"] for s in inv["sites"].values() for v in s["vlans"]}
    supernet = inv["internal_supernet"]
    for rule in inv["policy"]:
        if rule["from"] == "internet":
            continue
        for v in local:
            if rule["from"] not in (v["zone"], "any"):
                continue
            target = "ACCEPT" if rule["action"] == "allow" else "DROP"
            dests = []
            if rule["to"] in ("internet", "any"):
                dests.append(f"! -d {supernet}")
            for z in sorted(zones) if rule["to"] == "any" else [rule["to"]]:
                dests += [f"-d {n}" for n in netlab.zone_subnets(inv, z)]
            for d in dests:
                if d == f"-d {v['subnet']}":
                    continue
                rules.append({
                    "match": f"-i {site['trunk_port']}.{v['id']} -s {v['subnet']} {d}",
                    "target": target,
                })
    for w in wan_ifs:
        rules.append({"match": f"-i {w}", "target": "ACCEPT"})
    return rules


def main() -> None:
    inv = netlab.load()
    if OUT.exists():
        shutil.rmtree(OUT)
    links: list[tuple[str, str]] = []
    routers: dict[str, dict] = {
        name: {"interfaces": [], "wan_ifs": [], "default_gw": None, "edge_if": None}
        for name in inv["routers"]
    }
    routers[inv["internet"]["router"]] = {"interfaces": [], "wan_ifs": [], "default_gw": None, "edge_if": None}

    for w in inv["wan"]:
        links.append((f"{w['a']}:{w['a_if']}", f"{w['b']}:{w['b_if']}"))
        for me, my_if, my_ip, peer, peer_ip in (
            (w["a"], w["a_if"], w["a_ip"], w["b"], w["b_ip"]),
            (w["b"], w["b_if"], w["b_ip"], w["a"], w["a_ip"]),
        ):
            routers[me]["interfaces"].append({
                "name": my_if, "ip": my_ip, "description": f"spre {peer}",
                "ospf": "p2p" if w["ospf"] else None,
            })
            if w["ospf"]:
                routers[me]["wan_ifs"].append(my_if)
            elif me in inv["routers"] and inv["routers"][me].get("internet_edge"):
                routers[me]["default_gw"] = str(ipaddress.ip_interface(peer_ip).ip)
                routers[me]["edge_if"] = my_if

    l2_nodes: list[str] = []
    dhcp_routers: set[str] = set()
    for site_id, site in inv["sites"].items():
        r, sw, trunk = site["router"], site["switch"], site["trunk_port"]
        links.append((f"{r}:{trunk}", f"{sw}:eth1"))
        dhcp = []
        for v in site["vlans"]:
            iface = f"{trunk}.{v['id']}"
            prefix = ipaddress.ip_network(v["subnet"]).prefixlen
            routers[r]["interfaces"].append({
                "name": iface, "ip": f"{v['gateway']}/{prefix}",
                "description": f"VLAN {v['id']} {v['name']}", "ospf": "passive",
            })
            if "dhcp" in v:
                net = ipaddress.ip_network(v["subnet"])
                dhcp.append({
                    "vlan": v["id"], "name": v["name"], "iface": iface,
                    "start": net[v["dhcp"][0]], "end": net[v["dhcp"][1]],
                    "netmask": net.netmask, "gateway": v["gateway"],
                })
        if dhcp:
            dhcp_routers.add(r)
            write(r, "dnsmasq.conf", "dnsmasq.conf.j2", dhcp=dhcp)

        access_ports = []
        site_hosts = [h for h in inv["hosts"] if h["site"] == site_id]
        for port_no, h in enumerate(site_hosts, start=2):
            port = f"eth{port_no}"
            links.append((f"{sw}:{port}", f"{h['name']}:eth1"))
            access_ports.append({"port": port, "vlan": h["vlan"], "host": h["name"]})
            write(h["name"], "setup.sh", "host-setup.sh.j2",
                  ip=h.get("ip"), gateway=netlab.vlan_of(inv, h)["gateway"])
            l2_nodes.append(h["name"])
        write(sw, "setup.sh", "switch-setup.sh.j2",
              vlans=[v["id"] for v in site["vlans"]], access_ports=access_ports)
        l2_nodes.insert(0, sw)

        routers[r]["site"] = site
        routers[r]["subinterfaces"] = [v["id"] for v in site["vlans"]]
        routers[r]["trunk_port"] = trunk

    inet = inv["internet"]
    routers[inet["router"]]["interfaces"].append(
        {"name": inet["lan_if"], "ip": inet["lan_ip"], "description": "Internet", "ospf": None})
    srv = inet["server"]
    links.append((f"{inet['router']}:{inet['lan_if']}", f"{srv['name']}:eth1"))
    write(srv["name"], "setup.sh", "host-setup.sh.j2",
          ip=srv["ip"], gateway=str(ipaddress.ip_interface(inet["lan_ip"]).ip))
    l2_nodes.append(srv["name"])

    for name, r in routers.items():
        meta = inv["routers"].get(name, {})
        is_company = name in inv["routers"]
        lo = meta.get("loopback")
        interfaces = list(r["interfaces"])
        if lo:
            interfaces.insert(0, {"name": "lo", "ip": lo, "description": "router-id", "ospf": "passive"})
        write(name, "frr.conf", "frr.conf.j2",
              name=name, interfaces=interfaces, area=meta.get("ospf_area", 0),
              ospf=is_company, router_id=str(ipaddress.ip_interface(lo).ip) if lo else None,
              default_gw=r["default_gw"], originate_default=bool(r["default_gw"]))
        (OUT / "configs" / name / "daemons").write_text(
            (netlab.ROOT / "templates" / "daemons").read_text(encoding="utf-8"), encoding="utf-8")
        write(name, "setup.sh", "router-setup.sh.j2",
              trunk_port=r.get("trunk_port"), subinterfaces=r.get("subinterfaces", []),
              firewall=firewall_rules(inv, r["site"], r["wan_ifs"]) if is_company else [],
              nat_if=r["edge_if"], internal_supernet=inv["internal_supernet"],
              dhcp=name in dhcp_routers,
              dhcp_wait_iface=f"{r['trunk_port']}.{r['subinterfaces'][-1]}" if r.get("subinterfaces") else None)

    (OUT / "topology.clab.yml").write_text(env.get_template("topology.clab.yml.j2").render(
        lab_name=inv["lab_name"], images=inv["images"], routers=list(routers),
        dhcp_routers=dhcp_routers, l2_nodes=l2_nodes, links=links), encoding="utf-8")
    print(f"Generat: {OUT.relative_to(netlab.ROOT)}/ ({len(routers)} routere, "
          f"{len(l2_nodes)} switch-uri și host-uri, {len(links)} legături)")


if __name__ == "__main__":
    main()
