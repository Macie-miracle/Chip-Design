"""`python -m workbench serve` starts the local service (and the built UI)."""
from __future__ import annotations

import argparse
import os
import webbrowser


def main() -> None:
    ap = argparse.ArgumentParser(prog="workbench", description="Microelectronics Workbench local service")
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="Start the local API and UI")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--data", default=None, help="Project store directory (default ~/.microelectronics-workbench)")
    s.add_argument("--open", action="store_true", help="Open the browser")
    sub.add_parser("doctor", help="Report solver availability")
    args = ap.parse_args()

    if args.cmd == "doctor":
        from .adapters.registry import capabilities
        for a in capabilities()["adapters"]:
            state = "available" if a["available"] else "unavailable"
            print(f"{a['name']:<20} {state:<12} {a['version'] or ''} {a['reason']}")
        return

    if args.data:
        os.environ["MWB_DATA"] = args.data
    import uvicorn
    if args.open:
        webbrowser.open(f"http://{args.host}:{args.port}/")
    uvicorn.run("workbench.api:app", host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
