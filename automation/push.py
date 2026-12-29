#!/usr/bin/env python3
"""
push.py - render Jinja2 config templates, push them to network devices over SSH, and VERIFY the result.

Default mode is a DRY RUN: it prints what would be sent and touches nothing.
  python push.py                           dry run, all devices
  python push.py --device SW2              dry run, one device
  python push.py --backup-only             save running-configs, change nothing
  python push.py --verify-only             run the health checks, change nothing
  python push.py --apply --device SW2      push to ONE device first
  python push.py --apply                   push to every device

An --apply run, per device:
  1 baseline check  the management interface etc. must already exist and be up/up (skip with --force)
  2 backup          running-config saved to backups/
  3 push            rendered commands sent; rejected commands are listed
  4 verify          interfaces, routes, VLANs, ACLs, config, SSH, pings to the other devices
  5 save            'write memory' ONLY if nothing was rejected and every check passed
                    (otherwise the change is left unsaved so a reload rolls it back; --save-anyway overrides)

Credentials come from NET_USER / NET_PASS / NET_ENABLE, or are asked for. They are never written to disk.
"""
import argparse
import getpass
import os
import sys
from datetime import datetime
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

import checks

HERE = Path(__file__).parent
LOCKDOWN = "vty_lockdown.j2"
PING_MIN = 80  # percent; the first echo often fails while ARP resolves, so 4 of 5 passes


def load_inventory(path):
    with open(path) as f:
        return yaml.safe_load(f)


def make_env():
    # StrictUndefined: a missing variable is an error, not a silently empty string.
    return Environment(loader=FileSystemLoader(HERE / "templates"),
                       undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)


def render(env, inv, dev, skip_lockdown=False):
    """Combine the device's templates, in order, into a list of config lines."""
    ctx = {**inv["common"], **dev}
    lines = []
    for name in dev["templates"]:
        if skip_lockdown and name == LOCKDOWN:
            continue
        for line in env.get_template(name).render(**ctx).splitlines():
            if line.strip() and not line.strip().startswith("!"):
                lines.append(line.rstrip())
    return lines


def get_credentials():
    user = os.environ.get("NET_USER") or input("Username: ")
    pw = os.environ.get("NET_PASS") or getpass.getpass("Password: ")
    en = os.environ.get("NET_ENABLE") or getpass.getpass("Enable password (blank = same): ") or pw
    return user, pw, en


def connect(dev, user, pw, en):
    from netmiko import ConnectHandler  # imported here so dry runs need no netmiko
    conn = ConnectHandler(device_type="cisco_ios", host=dev["host"], username=user,
                          password=pw, secret=en, conn_timeout=20, fast_cli=False)
    conn.enable()
    return conn


def backup(conn, name, stage, stamp):
    (HERE / "backups").mkdir(exist_ok=True)
    path = HERE / "backups" / f"{name}_{stage}_{stamp}.cfg"
    path.write_text(conn.send_command("show running-config"))
    return path


def verify(conn, dev, inv, skip_ping=False):
    """Judge the device's actual state. Returns a list of problems (empty = healthy)."""
    problems = []
    problems += checks.check_interfaces(conn.send_command("show ip interface brief"), dev.get("interfaces"))
    if dev.get("routes"):
        problems += checks.check_routes(conn.send_command("show ip route"), dev["routes"])
    if dev.get("vlans"):
        problems += checks.check_vlans(conn.send_command("show vlan brief"), dev["vlans"])
    if dev.get("acls"):
        problems += checks.check_acls(conn.send_command("show access-lists"), dev["acls"])
    if dev.get("config_regex"):
        problems += checks.check_config(conn.send_command("show running-config"), dev["config_regex"])
    if "Enabled" not in conn.send_command("show ip ssh"):
        problems.append("SSH is not enabled")
    if not skip_ping:
        for other in inv["devices"]:
            if other["name"] == dev["name"]:
                continue
            pct = checks.ping_success(conn.send_command(f"ping {other['host']}", read_timeout=60))
            if pct < PING_MIN:
                problems.append(f"ping to {other['name']} ({other['host']}): {pct}% success")
    return problems


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inventory", default=str(HERE / "inventory.yaml"))
    ap.add_argument("--device", action="append", help="limit to this device name (repeatable)")
    ap.add_argument("--apply", action="store_true", help="really push the config")
    ap.add_argument("--backup-only", action="store_true", help="only save running-configs")
    ap.add_argument("--verify-only", action="store_true", help="only run the health checks")
    ap.add_argument("--no-lockdown", action="store_true", help=f"skip {LOCKDOWN} (script not on the Management VLAN)")
    ap.add_argument("--force", action="store_true", help="continue even if the baseline check fails")
    ap.add_argument("--save-anyway", action="store_true", help="write memory even if checks failed")
    ap.add_argument("--skip-ping", action="store_true", help="skip the ping checks in verify")
    ap.add_argument("--yes", action="store_true", help="skip the confirmation prompt")
    args = ap.parse_args()

    inv = load_inventory(args.inventory)
    env = make_env()
    devices = [d for d in inv["devices"] if not args.device or d["name"] in args.device]
    if not devices:
        sys.exit("No devices matched.")

    live = args.apply or args.backup_only or args.verify_only
    if args.apply and not args.yes:
        names = ", ".join(d["name"] for d in devices)
        if input(f"About to CHANGE the config of: {names}\nType YES to continue: ") != "YES":
            sys.exit("Aborted.")
    if live:
        user, pw, en = get_credentials()

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    results = []

    for dev in devices:
        name = dev["name"]
        cfg = render(env, inv, dev, args.no_lockdown)

        if not live:
            print(f"\n=== {name} ({dev['host']}) - DRY RUN, {len(cfg)} lines ===")
            print("\n".join(cfg))
            continue

        conn = None
        try:
            conn = connect(dev, user, pw, en)

            base = checks.check_interfaces(conn.send_command("show ip interface brief"), dev.get("interfaces"))
            if base and not args.force:
                results.append((name, "BASELINE", "; ".join(base)))
                continue

            if args.backup_only or args.apply:
                before = backup(conn, name, "before", stamp)
            if args.backup_only:
                results.append((name, "BACKED UP", before.name))
                continue

            rejected = []
            if args.apply:
                output = conn.send_config_set(cfg)
                rejected = checks.filter_rejected(checks.find_rejected(output), dev.get("allow_rejections"))
                backup(conn, name, "after", stamp)

            problems = verify(conn, dev, inv, args.skip_ping)

            clean = not rejected and not problems
            saved = False
            if args.apply and (clean or args.save_anyway):
                conn.save_config()
                saved = True

            for cmd, err in rejected:
                print(f"  [{name}] rejected: {cmd}  ->  {err}")
            for p in problems:
                print(f"  [{name}] check failed: {p}")

            if clean:
                results.append((name, "OK", "saved" if saved else "healthy"))
            else:
                note = f"{len(rejected)} rejected, {len(problems)} failed check(s)"
                if args.apply and not saved:
                    note += "; NOT SAVED (reload rolls back, or fix and re-run)"
                results.append((name, "CHECK", note))
        except Exception as exc:  # connection refused, auth failure, ACL lockout, timeout...
            results.append((name, "FAILED", str(exc).splitlines()[0] if str(exc) else type(exc).__name__))
        finally:
            if conn:
                conn.disconnect()

    if live:
        print("\nSummary")
        for name, status, note in results:
            print(f"  {name:<5} {status:<10} {note}")
        if any(s in ("FAILED", "BASELINE") for _, s, _ in results):
            sys.exit(1)


if __name__ == "__main__":
    main()
