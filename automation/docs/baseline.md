# Baseline: what must exist BEFORE running push.py

The script hardens and verifies a network that is already built and reachable. It does not create the topology. `push.py` checks the interfaces below before changing anything and refuses to touch a device that doesn't match (override with `--force`).

## 1. The base network

Three routers (R1 core and ISP gateway, R2 Floor 1, R3 Floor 2), two switches, RIPv2 with `no auto-summary`, VLANs 10/20 (Floor 1) and 30 (Floor 2), router-on-a-stick on R2 and R3.

| Device | Interface | IP | Purpose |
|---|---|---|---|
| R1 | Gig0/0, Gig0/1, Gig0/2 | .33/30, .37/30, 203.0.113.1/30 | links to R2, R3, ISP |
| R2 | Gig0/0, Gig0/2 | .34/30, .57/30 | links to R1, R3 |
| R2 | Gig0/1.10 / .20 / .99 | .17/29, .25/29, .41/29 | Admin, Management, device management |
| R3 | Gig0/0, Gig0/2 | .38/30, .58/30 | links to R1, R2 |
| R3 | Gig0/1.30 / .99 | .1/28, .49/29 | Development, device management |
| SW1 / SW2 | Vlan99 | .42/29, .50/29 | switch management |

R3's Gig0/1 must be a trunk with subinterfaces (not a plain routed port), and the SW2 uplink must be a trunk carrying VLANs 30 and 99.

## 2. Management addresses (added after the original lab)

Routers are managed on a **loopback**: a virtual interface that stays up as long as any link does. Managing a router by a link address means losing access whenever that one link fails.

```
! R1
interface Loopback0
 ip address 192.168.1.60 255.255.255.255
router rip
 passive-interface Loopback0

! R2: same, with 192.168.1.61        ! R3: same, with 192.168.1.62
```

RIP advertises the loopbacks automatically (they fall inside `network 192.168.1.0`). The user-VLAN ACLs already deny 192.168.1.32 to .63, so only the Management VLAN can reach them.

## 3. SSH bootstrap on every device (manual, once)

The script needs SSH before it can run, so this part can't be automated by it:

```
ip domain-name lab.local
username admin privilege 15 secret <password>
enable secret <password>
crypto key generate rsa            ! 1024 bits on Packet Tracer switches
ip ssh version 2
line vty 0 4
 transport input ssh
 login local
```

## 4. Where to run the script

From a host inside the Management range 192.168.1.24/29 (for example a PC at 192.168.1.29 on VLAN 20 with Python installed), because the VTY lockdown only accepts logins from there.

## 5. Address plan after these changes

| Block | Use |
|---|---|
| .0/28 | Development (VLAN 30) |
| .16/29 | Admin (VLAN 10) |
| .24/29 | Management department (VLAN 20), also the SSH source range |
| .32/30, .36/30 | R1-R2, R1-R3 links |
| .40/29, .48/29 | Device management, VLAN 99 (Floor 1, Floor 2) |
| .56/30 | R2-R3 link |
| .60 to .62 | Router loopbacks (R1, R2, R3), /32 each |
| .63 | Broadcast address of the /26 (not usable) |

## Known design weakness

SSH is allowed from the Management *department* (VLAN 20, the managers' PCs). A real network would use a dedicated IT/admin VLAN or a jump host for that role.
