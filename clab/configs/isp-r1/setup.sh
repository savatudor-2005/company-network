#!/bin/sh
set -e

ip route del default 2>/dev/null || true
sysctl -qw net.ipv4.ip_forward=1




