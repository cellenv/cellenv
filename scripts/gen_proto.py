"""Write proto/v1 from the code that implements it, so the contract and the code cannot drift.
CI runs this and fails if the committed files differ (`make proto-check`)."""
import json
import sys
from pathlib import Path

from cellenv.templates import REGISTRY
from cellenv_envelope.decision import CODES
from cellenv_envelope.policy import SPEC
from cellenv_protocol.messages import MESSAGES, PROTOCOL
from cellenv_server.schemas import JobRequest

OUT = Path(__file__).resolve().parents[1] / "proto" / "v1"

ENVELOPE = {
    "$schema": "https://json-schema.org/draft/2020-12/schema", "$id": "cellenv/v1/envelope.schema.json",
    "title": SPEC, "description": "A Cellenv safety policy. Layers combine by intersection: the strictest value wins.",
    "type": "object", "additionalProperties": False, "required": ["spec"],
    "properties": {
        "spec": {"const": SPEC}, "id": {"type": "string"}, "version": {"type": "string"},
        "channel_count": {"type": "integer", "minimum": 1},
        "max_amplitude_ua": {"type": "number", "exclusiveMinimum": 0},
        "max_width_us": {"type": "integer", "exclusiveMinimum": 0},
        "width_step_us": {"type": "integer", "exclusiveMinimum": 0},
        "max_channels_per_stim": {"type": "integer", "minimum": 1},
        "max_pulses_per_channel_per_s": {"type": "number", "exclusiveMinimum": 0},
        "max_charge_per_run_nc": {"type": "number", "exclusiveMinimum": 0},
        "max_charge_per_culture_day_nc": {"type": ["number", "null"], "exclusiveMinimum": 0},
        "blocked_channels": {"type": "array", "items": {"type": "integer", "minimum": 0}, "uniqueItems": True},
        "health_tiers": {"type": "array", "description": "[min_health, scale] pairs: limits scale with culture health",
                         "items": {"type": "array", "prefixItems": [{"type": "number", "minimum": 0, "maximum": 1},
                                                                    {"type": "number", "minimum": 0, "maximum": 1}],
                                   "minItems": 2, "maxItems": 2}},
    },
    "x-reason-codes": list(CODES),
}

TERM = {"type": "object", "required": ["name", "id"],
        "properties": {"name": {"type": ["string", "null"]},
                       "id": {"type": ["string", "null"], "description": "NCBITaxon, RRID (Cellosaurus) or CL identifier"}}}

RESULT = {
    "$schema": "https://json-schema.org/draft/2020-12/schema", "$id": "cellenv/v1/result.schema.json",
    "title": "cellenv-result/1 manifest.json", "type": "object",
    "required": ["format", "job_id", "state", "template", "params", "device", "simulated", "files", "safety"],
    "properties": {
        "format": {"const": "cellenv-result/1"}, "job_id": {"type": "string"},
        "state": {"enum": ["COMPLETED", "FAILED", "CANCELLED"]},
        "template": {"type": "object", "required": ["id", "version"],
                     "properties": {"id": {"type": "string"}, "version": {"type": "string"}}},
        "params": {"type": "object"}, "cellenv_core": {"type": "string"}, "device": {"type": "object"},
        # Which software carried the run out, beside which policy limited it. Optional: a result written
        # before this existed is still a valid cellenv-result/1, and reading those stays supported.
        "environment": {"type": "object", "required": ["spec", "digest"],
                        "properties": {"spec": {"const": "cellenv-environment/1"},
                                       "digest": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                                       "python": {"type": "string"}, "platform": {"type": "string"},
                                       "implementation": {"type": "string"},
                                       "cellenv": {"type": "object"},
                                       "component_count": {"type": "integer", "minimum": 0}}},
        "culture": {"type": "object", "required": ["id"], "description": "what was in the dish, as the lab described it (cellenv terms)",
                    "properties": {"id": {"type": "string"}, "species": TERM, "cell_line": TERM, "cell_type": TERM}},
        "simulated": {"type": "boolean"}, "started_at": {"type": "number"}, "ended_at": {"type": "number"},
        "total_charge_nc": {"type": "number", "minimum": 0},
        "safety": {"type": "object", "required": ["policy", "culture", "audit_head"],
                   "properties": {"policy": {"type": "object", "properties": {"id": {"type": "string"}, "version": {"type": "string"},
                                                                                "digest": {"type": "string"}}},
                                  "culture": {"type": "string"}, "health": {"type": "number"},
                                  "denied": {"type": "integer"},
                                  "failed": {"type": "integer", "description": "admitted pulses on which the device raised"},
                                  "delivered_charge_nc": {"type": "number", "minimum": 0, "description": "charge of the pulses the device confirmed"},
                                  "unconfirmed": {"type": "integer", "minimum": 0, "description": "admitted pulses with no word from the device: the process stopped during them"},
                                  "isolated": {"type": "boolean", "description": "the template ran in a process of its own"},
                                  "audit_head": {"type": "string"}}},
        "files": {"type": "array", "items": {"type": "object", "required": ["name", "bytes", "sha256"],
                                             "properties": {"name": {"type": "string"}, "bytes": {"type": "integer"},
                                                            "sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"}}}},
    },
}


def render() -> dict[str, str]:
    job = JobRequest.model_json_schema()
    job.update({"$schema": "https://json-schema.org/draft/2020-12/schema", "$id": "cellenv/v1/job.schema.json",
                "description": "POST /api/v1/jobs (and :validate). `params` follows templates/<id>.schema.json."})
    files = {"job.schema.json": job, "envelope.schema.json": ENVELOPE, "result.schema.json": RESULT,
             "messages.schema.json": {"title": PROTOCOL, "messages": {t: {"from": d, "required": list(r)}
                                                                      for t, (d, r) in MESSAGES.items()}}}
    for t in REGISTRY.values():
        files[f"templates/{t.id}.schema.json"] = {**t.schema(), "title": t.title}
    return {k: json.dumps(v, indent=2, ensure_ascii=False) + "\n" for k, v in files.items()}


def main() -> int:
    check = "--check" in sys.argv
    stale = []
    for name, text in render().items():
        p = OUT / name
        if check:
            if not p.exists() or p.read_text() != text:
                stale.append(name)
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(text)
    if stale:
        print("proto/v1 is out of date, run `make proto`: " + ", ".join(stale))
        return 1
    print("proto/v1 " + ("up to date" if check else "written"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
