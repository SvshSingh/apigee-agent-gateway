"""Write openapi/*.json from the services. With --check, fail if those files or the proxies are out of date."""
import json
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from services import fleet, orders

ROOT = Path(__file__).resolve().parent.parent
PROXIES = ROOT / "src/main/apigee/apiproxies"
APIS = {"fleet-v1": fleet.app, "orders-v1": orders.app}


def flows(proxy: str) -> dict:
    """operationId -> (path pattern, method) as the proxy routes them."""
    out = {}
    for flow in ET.parse(PROXIES / proxy / "apiproxy/proxies/default.xml").iter("Flow"):
        m = re.search(r'MatchesPath "(.+?)"\) and \(request\.verb = "(\w+)"', flow.findtext("Condition") or "")
        if m:
            out[flow.get("name")] = m.groups()
    return out


def operations(spec: dict) -> dict:
    return {op["operationId"]: (re.sub(r"\{.+?\}", "*", path), verb.upper())
            for path, verbs in spec["paths"].items() for verb, op in verbs.items()}


def main(check: bool) -> int:
    bad = 0
    for name, app in APIS.items():
        spec, file = app.openapi(), ROOT / "openapi" / f"{name}.json"
        text = json.dumps(spec, indent=2) + "\n"
        if check and (not file.exists() or file.read_text(encoding="utf-8") != text):
            print(f"{file.name} is out of date: run python -m tools.openapi")
            bad += 1
        elif not check:
            file.parent.mkdir(exist_ok=True)
            file.write_text(text, encoding="utf-8", newline="\n")
        for op, where in operations(spec).items():
            if flows(name).get(op) != where:
                print(f"{name}: {op} is {where} in the spec but {flows(name).get(op)} in the proxy")
                bad += 1
    return bad


if __name__ == "__main__":
    sys.exit(1 if main("--check" in sys.argv) else 0)
