"""cellenv-agent: run a device agent. Settings come from CELLENV_AGENT_* environment variables or flags."""
from __future__ import annotations

import argparse
import logging
import os
import signal
from pathlib import Path

from cellenv.envelope import Policy
from cellenv.template import MAX_STOP_S

from .agent import Agent, AgentConfig
from .limits import default_limits


def main(argv: list[str] | None = None) -> None:
    env = os.environ.get
    ap = argparse.ArgumentParser(prog="cellenv-agent", description=__doc__)
    ap.add_argument("--gateway", default=env("CELLENV_AGENT_GATEWAY", "http://127.0.0.1:8700"))
    ap.add_argument("--token", default=env("CELLENV_AGENT_TOKEN"), help="device token (or CELLENV_AGENT_TOKEN)")
    ap.add_argument("--backend", default=env("CELLENV_AGENT_BACKEND", "sim"))
    ap.add_argument("--device-kind", default=env("CELLENV_AGENT_DEVICE_KIND"))
    ap.add_argument("--policy", default=env("CELLENV_AGENT_POLICY_FILE"), help="device limits (cellenv-envelope/1 JSON)")
    ap.add_argument("--work-dir", default=env("CELLENV_AGENT_WORK_DIR", "agent-data"))
    ap.add_argument("--seed", type=int, default=None, help="sim backend seed")
    ap.add_argument("--isolate", action=argparse.BooleanOptionalAction, default=env("CELLENV_AGENT_ISOLATE", "1") != "0",
                    help="run each template in its own process, without the device or the guard in reach (default)")
    ap.add_argument("--gateway-key-file", default=env("CELLENV_AGENT_GATEWAY_KEY_FILE"),
                    help="a file of gateway keys, one per line (or CELLENV_AGENT_GATEWAY_KEYS). With any, this "
                         "agent runs an assignment only if the gateway signed it")
    ap.add_argument("--max-stop", type=float, default=float(env("CELLENV_AGENT_MAX_STOP_S", str(MAX_STOP_S))),
                    help="the longest a cancel or a lease ending may take to stop a run, in seconds")
    ap.add_argument("--log-level", default=env("CELLENV_AGENT_LOG_LEVEL", "INFO"))
    a = ap.parse_args(argv)
    if not a.token:
        ap.error("a device token is required (--token or CELLENV_AGENT_TOKEN)")
    logging.basicConfig(level=a.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    key = env("CELLENV_AGENT_AUDIT_KEY")
    gateway_keys = [k.encode() for k in (Path(a.gateway_key_file).read_text().split() if a.gateway_key_file
                                        else env("CELLENV_AGENT_GATEWAY_KEYS", "").split(",")) if k.strip()]
    cfg = AgentConfig(gateway=a.gateway, token=a.token, backend=a.backend,
                      device_kind=a.device_kind or a.backend,
                      device_options={"seed": a.seed} if a.seed is not None else {},
                      device_policy=Policy.load(a.policy) if a.policy else default_limits(a.device_kind or a.backend),
                      work_dir=Path(a.work_dir), audit_key=key.encode() if key else None,
                      isolate=a.isolate, max_stop_s=a.max_stop, gateway_keys=gateway_keys)
    agent = Agent(cfg)
    signal.signal(signal.SIGTERM, lambda *_: agent.stop())
    try:
        agent.run_forever()
    except KeyboardInterrupt:
        agent.stop()


if __name__ == "__main__":
    main()
