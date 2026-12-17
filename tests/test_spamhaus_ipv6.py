"""Exercise the actual network check with no SMTP or DNS traffic."""
import ast
from ipaddress import IPv6Address
from pathlib import Path
import sys
from types import ModuleType
from unittest.mock import Mock, call


def test_spamhaus_network_queries(monkeypatch):
    source = (Path(__file__).parents[1] / "management" / "status_checks.py").read_text(encoding="utf-8")
    fn = next(node for node in ast.parse(source).body
              if isinstance(node, ast.FunctionDef) and node.name == "run_network_checks")
    changes = ModuleType("geseidl_edition.status_changes")
    changes.probe_outbound_smtp = Mock(return_value=(0, 0))
    monkeypatch.setitem(sys.modules, changes.__name__, changes)
    dns = Mock()
    scope = dict(query_dns=dns, evaluate_spamhaus_lookup=Mock(), shell=Mock(), check_ufw=Mock())
    exec(compile(ast.Module(body=[fn], type_ignores=[]), "status_checks.py", "exec"), scope)
    ipv4 = call("17.2.0.192.zen.spamhaus.org", "A", nxdomain=None)
    for address in ("", "2001:db8::1", "2001:db8:a:b::fedc"):
        dns.reset_mock()
        scope["run_network_checks"]({"PUBLIC_IP": "192.0.2.17", "PUBLIC_IPV6": address}, Mock())
        expected = [ipv4]
        if address:
            reverse = IPv6Address(address).reverse_pointer.removesuffix(".ip6.arpa")
            expected.append(call(reverse + ".zen.spamhaus.org", "A", nxdomain=None))
        assert dns.call_args_list == expected
