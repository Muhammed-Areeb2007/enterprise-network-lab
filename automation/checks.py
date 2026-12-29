"""Pure functions that judge command output. No network access, so they can be unit-tested offline."""
import re

_IF_LINE = re.compile(
    r"^(\S+)\s+(\S+)\s+\S+\s+\S+\s+(administratively down|up|down)\s+(up|down)\s*$", re.I)


def normalize(name):
    """Gig0/1 -> gigabitethernet0/1 so short and long interface names compare equal."""
    n = name.strip().lower().replace(" ", "")
    for short, full in (("gig", "gigabitethernet"), ("fa", "fastethernet"),
                        ("lo", "loopback"), ("vl", "vlan")):
        if n.startswith(short) and not n.startswith(full):
            return full + n[len(short):]
    return n


def parse_interfaces(text):
    """Parse 'show ip interface brief' into {name: {ip, status, proto}}."""
    out = {}
    for line in text.splitlines():
        m = _IF_LINE.match(line.strip())
        if m:
            name, ip, status, proto = m.groups()
            out[normalize(name)] = {"ip": ip, "status": status.lower(), "proto": proto.lower()}
    return out


def check_interfaces(text, expected):
    """Every expected interface must exist, carry the expected IP, and be up/up."""
    have = parse_interfaces(text)
    problems = []
    for name, ip in (expected or {}).items():
        row = have.get(normalize(name))
        if row is None:
            problems.append(f"interface {name} not found")
            continue
        if row["ip"] != ip:
            problems.append(f"{name}: IP is {row['ip']}, expected {ip}")
        if row["status"] != "up" or row["proto"] != "up":
            problems.append(f"{name}: {row['status']}/{row['proto']}, expected up/up")
    return problems


def has_route(text, prefix):
    return re.search(r"(?<![\d.])" + re.escape(prefix) + r"(?!\d)", text) is not None


def check_routes(text, prefixes):
    return [f"route {p} missing from routing table" for p in (prefixes or []) if not has_route(text, p)]


def check_vlans(text, vlan_ids):
    return [f"VLAN {v} missing" for v in (vlan_ids or [])
            if not re.search(rf"^\s*{v}\s+\S+", text, re.M)]


def check_acls(text, names):
    return [f"ACL {n} not found" for n in (names or [])
            if not re.search(rf"access list {re.escape(str(n))}\s*$", text, re.I | re.M)]


def check_config(text, patterns):
    return [f"running-config has no match for /{p}/" for p in (patterns or [])
            if not re.search(p, text, re.M)]


def ping_success(text):
    m = re.search(r"Success rate is (\d+) percent", text)
    return int(m.group(1)) if m else 0


def find_rejected(output):
    """Return [(command, error_line)] for every command IOS rejected ('% ...' lines)."""
    rejected, last_cmd = [], ""
    for line in output.splitlines():
        s = line.strip()
        if not s or set(s) <= {"^"}:
            continue
        if s.startswith("% "):
            rejected.append((last_cmd, s))
        else:
            last_cmd = s.split("#", 1)[1].strip() if "#" in s else s
    return rejected


def filter_rejected(rejected, allow_patterns):
    return [r for r in rejected if not any(re.search(p, r[0]) for p in (allow_patterns or []))]
