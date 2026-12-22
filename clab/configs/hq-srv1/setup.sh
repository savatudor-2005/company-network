#!/bin/sh
ip route del default 2>/dev/null || true
ip link set eth1 up
ip addr add 10.10.30.10/24 dev eth1
ip route add default via 10.10.30.1
