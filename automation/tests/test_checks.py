import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
import checks

IF_BRIEF = """\
Interface              IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0     192.168.1.34    YES manual up                    up
GigabitEthernet0/1     unassigned      YES unset  up                    up
GigabitEthernet0/1.10  192.168.1.17    YES manual up                    up
GigabitEthernet0/1.99  192.168.1.41    YES manual up                    up
GigabitEthernet0/2     192.168.1.57    YES manual administratively down down
Vlan1                  unassigned      YES unset  administratively down down
"""

# Real output from the R2 screenshot
ROUTES = """\
Gateway of last resort is 192.168.1.33 to network 0.0.0.0
     192.168.1.0/24 is variably subnetted, 13 subnets, 4 masks
R       192.168.1.0/28 [120/1] via 192.168.1.58, 00:00:07, GigabitEthernet0/2
C       192.168.1.16/29 is directly connected, GigabitEthernet0/1.10
R       192.168.1.36/30 [120/1] via 192.168.1.33, 00:00:07, GigabitEthernet0/0
C       192.168.1.40/29 is directly connected, GigabitEthernet0/1.99
R*   0.0.0.0/0 [120/1] via 192.168.1.33, 00:00:07, GigabitEthernet0/0
"""

REJECT = """\
SW2(config)#ip domain-name lab.local
SW2(config)#crypto key generate rsa modulus 2048
                                  ^
% Invalid input detected at '^' marker.

SW2(config)#ip ssh version 2
"""


class T(unittest.TestCase):
    def test_interfaces_ok(self):
        self.assertEqual(checks.check_interfaces(IF_BRIEF, {"Gig0/0": "192.168.1.34",
                         "GigabitEthernet0/1.10": "192.168.1.17"}), [])

    def test_interface_wrong_ip_and_down_and_missing(self):
        p = checks.check_interfaces(IF_BRIEF, {"Gig0/0": "192.168.1.99", "Gig0/2": "192.168.1.57",
                                               "Loopback0": "192.168.1.61"})
        self.assertEqual(len(p), 3)
        self.assertTrue(any("expected 192.168.1.99" in x for x in p))
        self.assertTrue(any("administratively down" in x for x in p))
        self.assertTrue(any("Loopback0 not found" in x for x in p))

    def test_routes(self):
        self.assertEqual(checks.check_routes(ROUTES, ["192.168.1.0/28", "0.0.0.0/0", "192.168.1.40/29"]), [])
        # .0/28 must not be satisfied by .40/29 or similar prefixes
        self.assertEqual(len(checks.check_routes(ROUTES, ["192.168.1.48/29", "192.168.1.4/30"])), 2)

    def test_vlans_and_acls(self):
        vl = "10   Admin    active    Fa0/1\n999  BLACKHOLE active\n1002 fddi-default active\n"
        self.assertEqual(checks.check_vlans(vl, [10, 999]), [])
        self.assertEqual(checks.check_vlans(vl, [20, 100]), ["VLAN 20 missing", "VLAN 100 missing"])
        acl = "Standard IP access list VTY-ACCESS\n    10 permit 192.168.1.24, wildcard bits 0.0.0.7\nExtended IP access list ADMIN-IN\n"
        self.assertEqual(checks.check_acls(acl, ["VTY-ACCESS", "ADMIN-IN"]), [])
        self.assertEqual(checks.check_acls(acl, ["DEV-IN"]), ["ACL DEV-IN not found"])

    def test_ping(self):
        self.assertEqual(checks.ping_success("Success rate is 80 percent (4/5)"), 80)
        self.assertEqual(checks.ping_success("Success rate is 0 percent (0/5)"), 0)
        self.assertEqual(checks.ping_success("garbage"), 0)

    def test_rejected(self):
        r = checks.find_rejected(REJECT)
        self.assertEqual(len(r), 1)
        self.assertEqual(r[0][0], "crypto key generate rsa modulus 2048")
        self.assertEqual(checks.filter_rejected(r, [r"^crypto key"]), [])
        self.assertEqual(len(checks.filter_rejected(r, [r"^ntp"])), 1)


if __name__ == "__main__":
    unittest.main()
