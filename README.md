# Enterprise Network Lab: design, security and automation in Packet Tracer

A small enterprise network designed and built in Cisco Packet Tracer: three routers, two floors, three VLANs, RIPv2 routing and an ISP link. I secured it step by step (NAT, ACLs, SSH-only management, port security, DHCP snooping, a redundant link), tested every change with before/after evidence, and wrote a Python tool that renders and verifies the device configs.

**Covers:** VLANs and router-on-a-stick, RIPv2, NAT/PAT, extended ACLs, SSH-only management, port security, DHCP snooping, redundant routing, Python (Netmiko, Jinja2, unit tests).

## Topology

![Packet Tracer workspace of the final network](diagrams/packet-tracer-topology.png)

*The final network in Cisco Packet Tracer.*

![Logical diagram with addressing, VLANs and the added R2-R3 link](diagrams/topology.png)

| Block | Use | Block | Use |
|---|---|---|---|
| 192.168.1.0/28 | Development (VLAN 30) | 192.168.1.40/29, .48/29 | Device management (VLAN 99) |
| 192.168.1.16/29 | Admin (VLAN 10) | 192.168.1.56/30 | R2-R3 link (added) |
| 192.168.1.24/29 | Management (VLAN 20) | 192.168.1.60-.62 | Router loopbacks |
| 192.168.1.32/30, .36/30 | R1 links | 203.0.113.0/30 | ISP link (documentation range) |

## What changed

| # | Weakness in the base design | Fix |
|---|---|---|
| 1 | Private ISP link, no NAT; the ISP could reach internal hosts | PAT on R1, ISP link moved to a separate range |
| 2 | Any VLAN could reach any other | Extended ACLs on the user VLANs, with narrow DNS/web exceptions to the server |
| 3 | No secure management | VLAN 99, SSH v2 only, VTY ACL limiting logins to the Management VLAN |
| 4 | Open switch ports | Port security (sticky, max 1, shutdown), unused ports disabled in a dead VLAN |
| 5 | A rogue DHCP server could redirect clients | DHCP snooping with a trusted uplink only |
| 6 | One failed link isolated a floor | Second R2-R3 link; RIP reroutes automatically |

Also configured, not evidenced here: DHCP on the routers, DNS/HTTP and syslog on the server, NTP.

## Evidence

|                                                                                               |                                                                                    |
| --------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| **1. NAT/PAT**: the ISP can no longer ping an internal host; inside hosts share R1's address. |                                                                                    |
| Before: ISP pings 192.168.1.18, 5/5 ![](evidence/nat-before-isp-reaches-inside.png)           | After: same ping, 0/5 ![](evidence/nat-after-isp-blocked.png)                      |
| NAT table on R1 ![](evidence/nat-after-translation-table.png)                                 | Internet still reachable from a PC ![](evidence/nat-after-pc-reaches-internet.png) |

**2. Inter-VLAN ACLs**: Admin and Development are cut off from Management and each other; Management is unaffected. Before: Admin to Management works  
![](evidence/acl-before-admin-to-mgmt.png) After: blocked by R2  
![](evidence/acl-after-admin-to-mgmt.png) Before: Development to Admin and Management works  
![](evidence/acl-before-dev-to-admin-mgmt.png) After: blocked by R3  
![](evidence/acl-after-dev-to-admin-mgmt.png) Before: Admin to Development works  
![](evidence/acl-before-admin-to-dev.png) After: blocked  
![](evidence/acl-after-admin-to-dev.png) Management to Development, before  
![](evidence/acl-before-mgmt-to-dev.png) After: still allowed  
![](evidence/acl-after-mgmt-to-dev.png) R2 deny counters match the test pings  
![](evidence/acl-after-r2-counters.png) 

R3 deny counters  
![](evidence/acl-after-r3-counters.png)

**3. SSH-only management**: SSH works from Management and fails from Admin. Before: SSH disabled on R1  
![](evidence/ssh-before-disabled.png) 

After: Management PC logs in  
![](evidence/ssh-after-mgmt-login.png) Before: connection closed by the device  
![](evidence/ssh-before-connection-closed.png) After: Admin PC blocked (to R1: dropped by R2's ACL; to R2: refused by the VTY ACL)  
![](evidence/ssh-after-admin-blocked.png)

**4. Port security**: a different device on a locked port shuts it down. Before: port security disabled  
![](evidence/portsec-before-disabled.png) 

After: violation, port err-disabled, offending MAC recorded  
![](evidence/portsec-after-err-disabled.png) Before: a rogue PC reaches the gateway  
![](evidence/portsec-before-rogue-gateway.png) 

Before: and a Management PC  
![](evidence/portsec-before-rogue-mgmt.png)

**5. DHCP snooping**: with a rogue DHCP server attached, the PC keeps its real lease. Before: snooping disabled  
![](evidence/dhcp-before-snooping-off.png) 

After: snooping enabled, uplink trusted  
![](evidence/dhcp-after-snooping-on.png) 

Before: PC-A2 takes the rogue lease (10.66.66.11, gateway 10.66.66.1)  
![](evidence/dhcp-before-rogue-lease.png) After: PC-A2 keeps the real lease (192.168.1.22, gateway 192.168.1.17)  
![](evidence/dhcp-after-real-lease.png) Binding table  
![](evidence/dhcp-after-binding-table.png)  
**6. Redundant path**: with the R1-R2 link shut, the base network loses all routes; the hardened one reroutes through R3. Before: R2 Gig0/0 down  
![](evidence/resil-before-interfaces.png)   
After: R2 Gig0/0 down  
![](evidence/resil-after-interfaces.png)   
Before: only connected routes, no gateway  
![](evidence/resil-before-routes.png)   
After: everything, including the default route, via R3  
![](evidence/resil-after-routes.png)   
Before: pings turn to "unreachable"  
![](evidence/resil-before-ping.png)   
After: 55 of 55 replies, 0% loss  
![](evidence/resil-after-ping.png)

**6. Redundant path**  
With the R1-R2 link shut, the base network loses all routes, while the hardened network reroutes through R3.  
Before: R2 Gig0/0 down  
![Before interfaces](evidence/resil-before-interfaces.png)  
After: R2 Gig0/0 down  
![After interfaces](evidence/resil-after-interfaces.png)  
Before: Only connected routes, no gateway  
![Before routing table](evidence/resil-before-routes.png)  
After: Everything, including the default route, via R3  
![After routing table](evidence/resil-after-routes.png)  
Before: Pings return "unreachable"  
![Before ping test](evidence/resil-before-ping.png)  
After: 55 of 55 replies, 0% packet loss  
![After ping test](evidence/resil-after-ping.png)

## Automation

`automation/` holds a Python tool (Jinja2 templates + Netmiko) that renders each device's config from one inventory, backs up before pushing, verifies interfaces, routes, VLANs, ACLs and reachability afterwards, and only saves if every check passes. See [automation/README.md](automation/README.md).

## Limitations

- **Automation:** validated by rendering every device's config and by unit tests. A live push was not run, because Packet Tracer devices are not reachable from the host.
- **ACLs:** the screenshots show the first version, which allows replies with `established`. The templates in `automation/` tighten this (replies scoped to Management, a rule for NTP replies) but were not re-run in Packet Tracer. ACLs are also stateless, so a real firewall would replace them in production.
- **Failover time:** I showed that routes move to the backup path, not how long RIP takes (minutes with default timers). OSPF would be faster.
- **Management design:** SSH is allowed from the Management department VLAN. A real network would use a dedicated admin VLAN or jump host.
- **ARP inspection:** configured, but Packet Tracer has no ARP ACLs, so the printer and server ports are trusted instead.
