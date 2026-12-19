"""cellenv-agent-cl: the device agent for a CL1. Runs on (or next to) the CL1 and connects out to the lab
server or the hosted gateway. Same flags as cellenv-agent; backend and device kind default to cl / cl1."""
import sys

from cellenv_protocol.cli import main as agent_main


def main() -> None:
    args = sys.argv[1:]
    if "--backend" not in args:
        args = ["--backend", "cl", *args]
    if "--device-kind" not in args:
        args = ["--device-kind", "cl1", *args]
    agent_main(args)
