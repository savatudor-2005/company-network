#!/usr/bin/env python3
import argparse
import subprocess

import netlab

RELOAD = "/usr/lib/frr/frr-reload.py"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="arată doar diferențele")
    args = ap.parse_args()
    inv = netlab.load()
    for router in [*inv["routers"], inv["internet"]["router"]]:
        container = netlab.node_name(inv, router)
        src = netlab.ROOT / "clab" / "configs" / router / "frr.conf"
        subprocess.run(["docker", "cp", str(src), f"{container}:/tmp/frr.conf"], check=True)
        mode = "--test" if args.dry_run else "--reload"
        print(f"== {router} ({mode})")
        subprocess.run(["docker", "exec", container, "python3", RELOAD, mode, "/tmp/frr.conf"],
                       check=True)


if __name__ == "__main__":
    main()
