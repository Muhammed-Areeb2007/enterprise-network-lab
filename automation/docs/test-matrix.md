# Manual test matrix (policy)

`push.py --verify-only` proves the devices are *healthy* (interfaces, routes, VLANs, ACLs exist, devices reach each other). It cannot prove the *policy* works, because traffic that a router starts itself is not filtered by its own inbound ACL. These tests must run from PCs, in both directions, and are the evidence for the project write-up.

## Expected to work

| # | From | Test | Proves |
|---|---|---|---|
| 1 | PC-M1 | `ping 192.168.1.18` (Admin), `.3` (Dev), `.2` (server) | Management may reach everything; replies pass the Admin/Dev ACLs |
| 2 | PC-A1 | `ping 8.8.8.8` | Admin internet access through NAT |
| 3 | PC-D1 | `ping 8.8.8.8` | Development internet access |
| 4 | PC-A1 | browser to `http://dev-server.lab.local` | DNS query (rule 5), web request (rule 6), DNS reply and web reply through DEV-IN |
| 5 | PC-D1 | `ping dev-server.lab.local` | Same-VLAN DNS |
| 6 | PC-M1 | `ssh -l admin 192.168.1.42`, `.50`, `.60`, `.61`, `.62` | SSH to every device's management address |
| 7 | each device | `show ntp status` | NTP replies reach R1, R2, SW1, SW2 through DEV-IN rule 6 (R3 is same-subnet) |
| 8 | each PC | `ipconfig /renew` | DHCP works with snooping on |
| 9 | Dev-Server | Syslog page | Messages from all five devices |

## Expected to fail (and the counters should rise)

| # | From | Test | Blocked by |
|---|---|---|---|
| 10 | PC-A1 | `ping 192.168.1.3` and `192.168.1.26` | ADMIN-IN lines 40, 30 |
| 11 | PC-A1 | `ping 192.168.1.2` (server) | ADMIN-IN line 40 (only DNS and web are allowed) |
| 12 | PC-D1 | `ping 192.168.1.18` and `192.168.1.26` | DEV-IN line 30 |
| 13 | PC-A1, PC-D1 | `ssh -l admin 192.168.1.17` / `.1` / `.60` | VTY-ACCESS (and ADMIN-IN/DEV-IN for infrastructure) |
| 14 | PC-M1 | `telnet 192.168.1.42` | `transport input ssh` |
| 15 | ISP | `ping 192.168.1.18` | NAT: no inbound translation |
| 16 | rogue PC on a used port | ping the gateway | Port security: port goes err-disabled |
| 17 | rogue DHCP server | renew a PC lease | DHCP snooping: lease stays 192.168.1.x |

Run `show access-lists` on R2, R3 and any device after tests 10 to 13: the deny lines' match counters increase, which shows the ACL (not something else) stopped the traffic.

## Reverse direction (the usual place for mistakes)

Every "works" test above depends on a reply crossing a *different* ACL than the request. Test both: a request that works while its reply is dropped shows up as a timeout. Specifically check 4 (web page loads, not just DNS), 7 (NTP synchronized, not just configured) and 1 (ping Admin and Development from Management and read the reply).

## Failure test

Shut R2 Gig0/2, then from PC-M1 `ping -t 192.168.1.3`. Replies should resume after RIP converges (minutes with default timers). Use PC-M1 or another allowed pair: PC-A1 to PC-D1 is blocked by design and will always fail.

## Limits

- These ACLs are stateless. `established` matches any packet with the ACK or RST flag, so it is weaker than stateful inspection. Replies are scoped to the Management subnet to limit the exposure; a stateful firewall (zone-based or dedicated) is the production answer.
- Source addresses are not checked (no anti-spoofing).
