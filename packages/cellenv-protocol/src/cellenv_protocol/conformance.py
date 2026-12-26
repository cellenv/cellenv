"""Run the conformance suite for signed gateway messages (cellenv-agent/1) against this implementation.

The cases are JSON, so the same suite checks a gateway or an agent in any language: port this runner, not the
cases. The rules they check are rule 5 of proto/v1/messages.md. Every key in the suite is public: never use one.
"""
from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from .messages import ProtocolError, _signed_bytes, decode, gateway_key_id, sign_message, verify_message

SUITE_DIR = Path(__file__).resolve().parent / "conformance"


@dataclass
class Result:
    name: str
    kind: str
    ok: bool
    detail: str = ""


def load(directory: Path | None = None) -> Iterator[dict]:
    for path in sorted((directory or SUITE_DIR).glob("*.json")):
        yield from json.loads(path.read_text())["cases"]


def _run_case(case: dict) -> tuple[bool, str]:
    kind, want = case["kind"], case["expect"]

    if kind == "key_id":
        got = gateway_key_id(case["key"].encode())
        return got == want["key_id"], f"key_id {got}"

    if kind == "sign":
        # `message` is JSON text, not an object: how a number was written is part of what is signed.
        signed = sign_message(json.loads(case["message"]), case["key"].encode(), now=case["now_s"])
        canonical = _signed_bytes(signed).decode()
        if canonical != want["canonical"]:
            return False, f"canonical {canonical}"
        return signed["sig"] == want["sig"], f"sig {signed['sig']}"

    if kind == "verify":
        try:
            verify_message(decode(case["frame"], expect_from="gateway"), [k.encode() for k in case["keys"]],
                           now=case["now_s"])
        except ProtocolError as exc:
            return not want["accepted"], f"refused: {exc}"
        return want["accepted"], "accepted"

    raise ValueError(f"unknown case kind {kind!r}")


def run(directory: Path | None = None) -> list[Result]:
    out = []
    for case in load(directory):
        try:
            ok, detail = _run_case(case)
        except Exception as exc:                      # a raise is a failure, with the reason
            ok, detail = False, f"{type(exc).__name__}: {exc}"
        out.append(Result(case["name"], case["kind"], ok, detail))
    return out
