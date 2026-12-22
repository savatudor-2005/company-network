# Simulated Company Network (HQ + Branch)

A two-site enterprise network built with [Containerlab](https://containerlab.dev) and
[FRRouting](https://frrouting.org). The whole configuration is generated in Python from a single
YAML file, and an automated test suite checks that what should work works and what should be
blocked is blocked.

**What it demonstrates:** VLANs and 802.1Q trunking, OSPF routing, NAT, DHCP, zone-based firewall,
configuration generated from templates (Jinja2) and automated network testing.

> Status: 54/54 tests pass on the running lab (Containerlab 0.83, FRR 10.2.1).

## Topology

```mermaid
flowchart LR
    subgraph INET[Simulated Internet]
        isp[isp-r1<br/>ISP] --- inet[inet-srv1<br/>203.0.113.10]
    end
    subgraph HQ[Headquarters]
        hqr[hq-r1<br/>OSPF, NAT, DHCP, firewall] ---|802.1Q trunk| hqsw[hq-sw1]
        hqsw --- it[hq-it1<br/>VLAN 10 IT]
        hqsw --- sales[hq-sales1<br/>VLAN 20 Sales]
        hqsw --- srv[hq-srv1<br/>VLAN 30 Servers]
        hqsw --- g1[hq-guest1<br/>VLAN 99 Guest]
    end
    subgraph BR[Branch]
        brr[br-r1<br/>OSPF, DHCP, firewall] ---|802.1Q trunk| brsw[br-sw1]
        brsw --- st[br-staff1<br/>VLAN 10 Staff]
        brsw --- g2[br-guest1<br/>VLAN 99 Guest]
    end
    hqr ---|WAN 10.255.0.0/30<br/>OSPF area 0| brr
    hqr ---|198.51.100.0/30<br/>NAT| isp
```

## IP addressing plan

| Site | VLAN | Role | Subnet | Gateway | DHCP |
|---|---|---|---|---|---|
| HQ | 10 | IT | 10.10.10.0/24 | 10.10.10.1 | .100 - .199 |
| HQ | 20 | Sales | 10.10.20.0/24 | 10.10.20.1 | .100 - .199 |
| HQ | 30 | Servers | 10.10.30.0/24 | 10.10.30.1 | static (hq-srv1 = .10) |
| HQ | 99 | Guest | 10.10.99.0/24 | 10.10.99.1 | .100 - .249 |
| Branch | 10 | Staff | 10.20.10.0/24 | 10.20.10.1 | .100 - .199 |
| Branch | 99 | Guest | 10.20.99.0/24 | 10.20.99.1 | .100 - .249 |

| Link | Subnet | Addresses |
|---|---|---|
| HQ - Branch WAN | 10.255.0.0/30 | hq-r1 .1, br-r1 .2 |
| Loopbacks (OSPF router ID) | 10.255.255.0/24 | hq-r1 .1, br-r1 .2 |
| HQ - ISP | 198.51.100.0/30 | isp-r1 .1, hq-r1 .2 |
| Simulated Internet | 203.0.113.0/24 | isp-r1 .1, inet-srv1 .10 |

Numbering scheme: the second octet is the site (10 = HQ, 20 = branch), the third is the VLAN.
"Public" addresses come from the RFC 5737 documentation ranges so they never clash with real networks.

## Security policy

| From | To | Action |
|---|---|---|
| Guest | Staff, Servers | deny |
| Guest | Internet | allow |
| Staff | Servers, Staff (both sites), Internet | allow |
| Servers | Internet | allow |
| Internet | anything inside | deny (outbound NAT only) |
| anything else | | denied by default |

The policy is written once, in `inventory/network.yaml`. Both the `iptables` rules and the test
matrix are generated from it, so the rules and the tests can never disagree.

## Design highlights

- **Router-on-a-stick:** one 802.1Q trunk per site, one subinterface per VLAN.
- **OSPF, single area:** passive interfaces towards users (no rogue neighbours), point-to-point
  WAN link (no DR/BDR election), and HQ advertises the default route with
  `default-information originate`, so the branch learns its way to the Internet automatically.
- **Centralised Internet exit:** all traffic leaves through HQ with PAT/masquerade.
- **Firewall:** default deny, stateful (`ESTABLISHED,RELATED`), filtering as close to the source as
  possible, and every rule matches the ingress interface as well as the source subnet, so a guest
  who spoofs an IT address is still blocked.
- **Infrastructure as Code:** inventory validation catches overlapping subnets, gateways outside
  their subnet and invalid DHCP ranges before anything is deployed.

## Problems found and fixed

Repeatedly rebuilding the lab from scratch (`make destroy && make deploy && make test`) surfaced
three timing issues:

1. **A host booted before its DHCP server** and gave up after 60 seconds. Fixed with `udhcpc -b`,
   which keeps retrying in the background like a real DHCP client.
2. **dnsmasq started before FRR had assigned the gateway addresses** to the subinterfaces and
   exited. Confirmed by starting it manually; fixed by waiting for the address and using
   `bind-dynamic`.
3. **A test checked the branch default route too early**, right after the OSPF adjacency reached
   Full but before the type 5 LSA arrived. Routing tests now retry for up to 60 seconds to allow
   the network to converge.

## How to run

Requirements: Linux (or WSL2 on Windows), Docker, [Containerlab](https://containerlab.dev/install/)
and Python 3.10+.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
make image          # build the router image (FRR + iptables + dnsmasq)
make deploy         # generate the configs and start the lab
make test           # run all tests against the running lab
make destroy        # stop and remove the lab
```

Without a running lab, `make test-offline` checks the inventory, the policy and the generator.

To make a change: edit `inventory/network.yaml`, then run `make apply` (FRR only, no restart)
or `make deploy` (the whole lab).

## Project structure

```
inventory/network.yaml   single source of truth: sites, VLANs, addresses, policy
templates/               Jinja2 templates: FRR, firewall/NAT, DHCP, switch, host, topology
scripts/netlab.py        inventory loading and validation, policy evaluation
scripts/generate.py      generates clab/ from the inventory and templates
scripts/apply.py         pushes FRR config to running routers (frr-reload)
clab/                    generated output: topology.clab.yml and configs/<node>/
tests/                   offline tests and tests against the running lab
images/router/           Dockerfile for the routers
docs/decizii.md          design decisions in detail (Romanian)
```

## Next steps

- Centralised DHCP server at HQ with DHCP relay on the routers
- IPsec/WireGuard tunnel instead of the direct WAN link
- Redundancy: a second WAN link and OSPF failover, with a test that cuts a link
- Run the tests in GitHub Actions on every commit
