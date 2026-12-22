#!/bin/sh
set -e

ip route del default 2>/dev/null || true
sysctl -qw net.ipv4.ip_forward=1

ip link set eth1 up
ip link add link eth1 name eth1.10 type vlan id 10 2>/dev/null || true
ip link set eth1.10 up
ip link add link eth1 name eth1.20 type vlan id 20 2>/dev/null || true
ip link set eth1.20 up
ip link add link eth1 name eth1.30 type vlan id 30 2>/dev/null || true
ip link set eth1.30 up
ip link add link eth1 name eth1.99 type vlan id 99 2>/dev/null || true
ip link set eth1.99 up

iptables -F FORWARD
iptables -P FORWARD DROP
iptables -A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
iptables -A FORWARD -i eth1.99 -s 10.10.99.0/24 -d 10.10.10.0/24 -j DROP
iptables -A FORWARD -i eth1.99 -s 10.10.99.0/24 -d 10.10.20.0/24 -j DROP
iptables -A FORWARD -i eth1.99 -s 10.10.99.0/24 -d 10.20.10.0/24 -j DROP
iptables -A FORWARD -i eth1.99 -s 10.10.99.0/24 -d 10.10.30.0/24 -j DROP
iptables -A FORWARD -i eth1.99 -s 10.10.99.0/24 ! -d 10.0.0.0/8 -j ACCEPT
iptables -A FORWARD -i eth1.10 -s 10.10.10.0/24 -d 10.10.30.0/24 -j ACCEPT
iptables -A FORWARD -i eth1.20 -s 10.10.20.0/24 -d 10.10.30.0/24 -j ACCEPT
iptables -A FORWARD -i eth1.10 -s 10.10.10.0/24 -d 10.10.20.0/24 -j ACCEPT
iptables -A FORWARD -i eth1.10 -s 10.10.10.0/24 -d 10.20.10.0/24 -j ACCEPT
iptables -A FORWARD -i eth1.20 -s 10.10.20.0/24 -d 10.10.10.0/24 -j ACCEPT
iptables -A FORWARD -i eth1.20 -s 10.10.20.0/24 -d 10.20.10.0/24 -j ACCEPT
iptables -A FORWARD -i eth1.10 -s 10.10.10.0/24 ! -d 10.0.0.0/8 -j ACCEPT
iptables -A FORWARD -i eth1.20 -s 10.10.20.0/24 ! -d 10.0.0.0/8 -j ACCEPT
iptables -A FORWARD -i eth1.30 -s 10.10.30.0/24 ! -d 10.0.0.0/8 -j ACCEPT
iptables -A FORWARD -i eth2 -j ACCEPT

iptables -t nat -F POSTROUTING
iptables -t nat -A POSTROUTING -s 10.0.0.0/8 -o eth3 -j MASQUERADE

for i in $(seq 30); do
  ip -4 addr show eth1.99 | grep -q inet && break
  sleep 1
done
dnsmasq --conf-file=/etc/dnsmasq.d/lab.conf
