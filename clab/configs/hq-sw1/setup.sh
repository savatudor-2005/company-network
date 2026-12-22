#!/bin/sh
set -e
ip link add br0 type bridge vlan_filtering 1 2>/dev/null || true
ip link set br0 up

ip link set eth1 master br0
ip link set eth1 up
bridge vlan del vid 1 dev eth1 2>/dev/null || true
bridge vlan add vid 10 dev eth1
bridge vlan add vid 20 dev eth1
bridge vlan add vid 30 dev eth1
bridge vlan add vid 99 dev eth1

ip link set eth2 master br0
ip link set eth2 up
bridge vlan del vid 1 dev eth2 2>/dev/null || true
bridge vlan add vid 10 dev eth2 pvid untagged
ip link set eth3 master br0
ip link set eth3 up
bridge vlan del vid 1 dev eth3 2>/dev/null || true
bridge vlan add vid 20 dev eth3 pvid untagged
ip link set eth4 master br0
ip link set eth4 up
bridge vlan del vid 1 dev eth4 2>/dev/null || true
bridge vlan add vid 30 dev eth4 pvid untagged
ip link set eth5 master br0
ip link set eth5 up
bridge vlan del vid 1 dev eth5 2>/dev/null || true
bridge vlan add vid 99 dev eth5 pvid untagged
