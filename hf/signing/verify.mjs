// The rules for signed gateway messages (cellenv-agent/1, rule 5 of proto/v1/messages.md) in JavaScript, and
// a check of them against the suite. No dependencies:  node verify.mjs [data/cases.jsonl]
import { createHmac, timingSafeEqual } from "node:crypto";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const TOKEN = /\s*("(?:[^"\\]|\\.)*"|-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|true|false|null|[{}[\],:])/y;

/** Read JSON, keeping each number as the text it was sent with: JSON.parse would turn 1.0 into 1. */
export function read(text) {
  JSON.parse(text); // refuses what is not JSON, so the reader below can be simple
  TOKEN.lastIndex = 0;
  const next = () => TOKEN.exec(text)[1];
  const value = (t) => {
    if (t === "{") {
      const map = new Map();
      for (let k = next(); k !== "}"; k = next()) {
        if (k === ",") k = next();
        next(); // the colon
        map.set(JSON.parse(k), value(next()));
      }
      return map;
    }
    if (t === "[") {
      const list = [];
      for (let v = next(); v !== "]"; v = next()) list.push(value(v === "," ? next() : v));
      return list;
    }
    return /^[-\d]/.test(t) ? { number: t } : JSON.parse(t);
  };
  return value(next());
}

const byCodePoint = (a, b) => Buffer.compare(Buffer.from(a), Buffer.from(b)); // UTF-8 sorts by code point
const quoted = (s) => JSON.stringify(s).replace(/[\u007f-\uffff]/g, (c) => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));

export function canonical(v) {
  if (v instanceof Map) return `{${[...v.keys()].sort(byCodePoint).map((k) => `${quoted(k)}:${canonical(v.get(k))}`).join(",")}}`;
  if (Array.isArray(v)) return `[${v.map(canonical).join(",")}]`;
  if (typeof v === "string") return quoted(v);
  return v === null || typeof v === "boolean" ? String(v) : v.number;
}

const hmac = (key, text) => createHmac("sha256", key).update(text).digest("hex");
export const keyId = (key) => hmac(key, "cellenv-gateway-key-id").slice(0, 12);

/** True if one of `keys` signed this frame no more than `maxAge` seconds from `now`. */
export function verify(frame, keys, now = Date.now() / 1000, maxAge = 300) {
  const msg = read(frame);
  const sig = msg.get("sig"), kid = msg.get("key_id"), issued = msg.get("issued_at");
  if (typeof sig !== "string" || !/^[0-9a-f]{64}$/.test(sig) || typeof kid !== "string" || !kid) return false;
  msg.delete("sig");
  const text = canonical(msg);
  if (!keys.some((k) => timingSafeEqual(Buffer.from(sig), Buffer.from(hmac(k, text))))) return false;
  return typeof issued?.number === "string" && Math.abs(now - Number(issued.number)) <= maxAge;
}

function passes({ kind, expect, ...c }) {
  if (kind === "key_id") return keyId(c.key) === expect.key_id;
  if (kind === "verify") return verify(c.frame, c.keys, c.now_s) === expect.accepted;
  if (kind !== "sign") throw new Error(`unknown case kind ${kind}`);
  const msg = read(c.message);
  // The gateway writes issued_at as Python does: a whole second keeps its ".0".
  msg.set("issued_at", { number: Number.isInteger(c.now_s) ? `${c.now_s}.0` : String(c.now_s) });
  msg.set("key_id", keyId(c.key));
  return canonical(msg) === expect.canonical && hmac(c.key, canonical(msg)) === expect.sig;
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const path = process.argv[2] ?? new URL("data/cases.jsonl", import.meta.url);
  const cases = readFileSync(path, "utf8").trim().split("\n").map((l) => JSON.parse(JSON.parse(l).case));
  const failed = cases.filter((c) => !passes(c)).map((c) => c.name);
  console.log(failed.length ? `FAIL ${failed.join(", ")}` : `${cases.length} cases pass`);
  process.exitCode = failed.length ? 1 : 0;
}
