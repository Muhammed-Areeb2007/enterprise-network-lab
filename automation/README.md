# Enterprise network automation

Pushes a hardened configuration to a small three-router, two-switch, three-VLAN network  
(built in Cisco Packet Tracer), then checks that the network is actually healthy.  
It replaces hand-pasting commands into each device, which is where configuration mistakes come from.

## Why automate this

| Manual approach | This repo |
|---|---|
| Paste the same block into five CLIs | Write it once as a template, render it per device |
| Typos and skipped devices go unnoticed | Missing variables are errors; rejected commands are reported per device |
| No record of what changed | Running-config saved before and after each push |
| "It accepted my commands" counts as success | Interfaces, routes, VLANs, ACLs and reachability are checked after the push |
| A bad change gets saved | `write memory` only runs if every check passed; otherwise a reload rolls back |

## What is in here

| Path | Purpose |
|---|---|
| `inventory.yaml` | Devices, management IPs, shared values, and what to verify per device |
| `templates/*.j2` | Config text with `{{ blanks }}`: logging/SSH, NAT, ACLs, switch hardening, SSH lockdown |
| `push.py` | Renders templates, backs up, pushes, verifies, saves |
| `checks.py` | The verification logic (pure functions, no network access) |
| `tests/test_checks.py` | Unit tests for `checks.py`, using real device output (`python -m unittest discover -s tests`) |
| `docs/baseline.md` | What must already be configured, and the address plan |
| `docs/test-matrix.md` | PC-based policy tests the script cannot do |

## Terms

- **Jinja2**: templating. `{{ syslog }}` is replaced by the value from the inventory.
- **YAML**: the readable format of the inventory.
- **Netmiko**: a Python library that logs in over SSH, sends commands, and reads the output.
- **Baseline**: the configuration that must exist before automation can run.
- **Dry run**: show what would happen without doing it.

## Setup

```
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

```
python push.py                          # dry run: prints every device's config
python push.py --device SW2             # dry run for one device
python push.py --backup-only            # save running-configs, change nothing
python push.py --verify-only            # run the health checks, change nothing
python push.py --apply --device SW2     # push to ONE device first
python push.py --apply                  # push to all devices
```

Credentials come from `NET_USER`, `NET_PASS` and `NET_ENABLE`, or are asked for at run time.
They are never written to a file.

## What an --apply run does, per device

1. **Baseline check**: the device's interfaces (management IP, uplinks) must exist, carry the

   expected IPs, and be up/up. If not, the device is skipped and reported as `BASELINE`.
2. **Backup**: running-config saved to `backups/` (git-ignored).
3. **Push**: templates rendered in order and sent. Rejected commands are listed with the command text.
4. **Verify**: interfaces, expected routes, VLANs, ACLs, config patterns, SSH, and pings to the other devices.
5. **Save**: `write memory` only if nothing was rejected and every check passed.

   Otherwise the change stays unsaved: reload to roll back, or fix and re-run.

Status per device: `OK`, `CHECK` (pushed but something needs a look), `BASELINE`, `FAILED`.

## What verification does NOT prove

It shows each device is healthy and that the devices reach each other. It does not prove the
security policy, because traffic that a router originates is not filtered by its own inbound ACL.
`docs/test-matrix.md` lists the PC-based tests (allowed and blocked, both directions) to run after a push.

## Read before applying

1. **Check the baseline** in `docs/baseline.md`. It includes loopback management addresses on the

   routers and the one-time SSH bootstrap, which this script cannot do for you.
2. **The lockdown can lock out the script.** Run it from a host in the Management range, or pass

   `--no-lockdown`. Keep a console/CLI tab open as a way back in.
3. **ACLs are deleted and rebuilt** on each run (`no ip access-list ...` then re-created), so reruns

   never leave stale or duplicate rules. During those few commands the interface briefly has no ACL.
4. **Test on one device first**, then all five.
5. **Packet Tracer rejects some commands** (NTP or ARP inspection on some versions). The script lists 

   them; add a regex under `allow_rejections` in the inventory once you've confirmed it's a simulator limit.
6. **Backups are git-ignored.** They hold internal addressing and hashed secrets.

## Reaching Packet Tracer devices

Devices inside Packet Tracer are not reachable from your PC by default. Options: Cloud-PT bridged
to a loopback adapter (fiddly), rebuilding the topology in GNS3/EVE-NG/CML with real IOS images, or
using the dry run and pasting the rendered output into each CLI.

## Limitations

- Stateless ACLs: `established` is not stateful inspection. A real firewall would replace this.
- No anti-spoofing on user VLANs.
- The script adds and replaces what its templates cover; it does not detect or undo unrelated manual changes.
- SSH is permitted from the Management department VLAN rather than a dedicated IT VLAN.
- RIP converges slowly after a failure; OSPF would be faster.
