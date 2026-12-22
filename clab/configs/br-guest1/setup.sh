#!/bin/sh
ip route del default 2>/dev/null || true
ip link set eth1 up
udhcpc -i eth1 -b
