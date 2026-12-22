# Rețea de companie simulată (sediu + filială)

Rețea enterprise cu două locații, construită în [Containerlab](https://containerlab.dev) cu routere
[FRRouting](https://frrouting.org). Toată configurația se generează în Python dintr-un singur fișier
YAML, iar un set de teste verifică automat că merge ce trebuie să meargă și că e blocat ce trebuie blocat.

**Ce demonstrează:** VLAN-uri și trunk 802.1Q, rutare OSPF, NAT, DHCP, firewall între zone,
configurare generată din șabloane (Jinja2) și testare automată a rețelei.

> Stare: 54/54 teste trec pe laboratorul pornit (Containerlab 0.83, FRR 10.2.1).

## Topologie

```mermaid
flowchart LR
    subgraph INET[Internet simulat]
        isp[isp-r1<br/>ISP] --- inet[inet-srv1<br/>203.0.113.10]
    end
    subgraph HQ[Sediu central]
        hqr[hq-r1<br/>OSPF, NAT, DHCP, firewall] ---|trunk 802.1Q| hqsw[hq-sw1]
        hqsw --- it[hq-it1<br/>VLAN 10 IT]
        hqsw --- sales[hq-sales1<br/>VLAN 20 Vanzari]
        hqsw --- srv[hq-srv1<br/>VLAN 30 Servere]
        hqsw --- g1[hq-guest1<br/>VLAN 99 Guest]
    end
    subgraph BR[Filială]
        brr[br-r1<br/>OSPF, DHCP, firewall] ---|trunk 802.1Q| brsw[br-sw1]
        brsw --- st[br-staff1<br/>VLAN 10 Staff]
        brsw --- g2[br-guest1<br/>VLAN 99 Guest]
    end
    hqr ---|WAN 10.255.0.0/30<br/>OSPF area 0| brr
    hqr ---|198.51.100.0/30<br/>NAT| isp
```

## Plan de adrese IP

| Locație | VLAN | Rol | Subrețea | Gateway | DHCP |
|---|---|---|---|---|---|
| Sediu | 10 | IT | 10.10.10.0/24 | 10.10.10.1 | .100 - .199 |
| Sediu | 20 | Vânzări | 10.10.20.0/24 | 10.10.20.1 | .100 - .199 |
| Sediu | 30 | Servere | 10.10.30.0/24 | 10.10.30.1 | static (hq-srv1 = .10) |
| Sediu | 99 | Guest | 10.10.99.0/24 | 10.10.99.1 | .100 - .249 |
| Filială | 10 | Staff | 10.20.10.0/24 | 10.20.10.1 | .100 - .199 |
| Filială | 99 | Guest | 10.20.99.0/24 | 10.20.99.1 | .100 - .249 |

| Legătură | Subrețea | Adrese |
|---|---|---|
| WAN sediu - filială | 10.255.0.0/30 | hq-r1 .1, br-r1 .2 |
| Loopback (router-id OSPF) | 10.255.255.0/24 | hq-r1 .1, br-r1 .2 |
| Sediu - ISP | 198.51.100.0/30 | isp-r1 .1, hq-r1 .2 |
| Internet simulat | 203.0.113.0/24 | isp-r1 .1, inet-srv1 .10 |

Regula de numerotare: al doilea octet e locația (10 = sediu, 20 = filială), al treilea e VLAN-ul.
Adresele "publice" sunt din blocurile de documentare RFC 5737, ca să nu se ciocnească cu nimic real.

## Politica de securitate

| De la | Către | Acțiune |
|---|---|---|
| Guest | Angajați, Servere | blocat |
| Guest | Internet | permis |
| Angajați | Servere, Angajați (ambele locații), Internet | permis |
| Servere | Internet | permis |
| Internet | orice din interior | blocat (doar NAT de ieșire) |
| orice altceva | | blocat implicit |

Politica e scrisă o singură dată, în `inventory/network.yaml`. Din ea se generează și regulile
`iptables`, și matricea de teste, deci regulile și testele nu pot spune lucruri diferite.

## Cum rulează

Ai nevoie de Linux (sau WSL2 pe Windows), Docker, [Containerlab](https://containerlab.dev/install/) și Python 3.10+.

```bash
pip install -r requirements.txt
make image          # construiește imaginea routerelor (FRR + iptables + dnsmasq)
make deploy         # generează configurațiile și pornește laboratorul
make test           # rulează testele
make destroy        # oprește laboratorul
```

Fără laborator pornit, `make test-offline` verifică inventarul, politica și generatorul.

Pentru o schimbare: editezi `inventory/network.yaml`, apoi `make apply` (doar FRR, fără restart)
sau `make deploy` (tot laboratorul).

## Structura proiectului

```
inventory/network.yaml   sursa unică de adevăr: situri, VLAN-uri, adrese, politică
templates/               șabloane Jinja2: FRR, firewall/NAT, DHCP, switch, host, topologie
scripts/netlab.py        citirea și validarea inventarului, evaluarea politicii
scripts/generate.py      generează clab/ din inventar și șabloane
scripts/apply.py         aplică configurația FRR pe routerele pornite (frr-reload)
clab/                    rezultat generat: topology.clab.yml și configs/<nod>/
tests/                   teste offline și teste pe laboratorul pornit
images/router/           Dockerfile pentru routere
docs/decizii.md          de ce am ales așa și ce aș face altfel în producție
```

## Ce urmează

- DHCP centralizat pe un server din sediu, cu DHCP relay pe routere
- Tunel IPsec/WireGuard în loc de legătura WAN directă
- Redundanță: a doua legătură WAN și failover OSPF, cu test care taie o legătură
- Rularea testelor în GitHub Actions la fiecare commit
