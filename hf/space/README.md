---
title: Cellenv envelope playground
emoji: ⚡
colorFrom: indigo
colorTo: green
sdk: static
pinned: true
license: apache-2.0
short_description: Stack stimulation policies and see what a pulse plan may do
tags:
  - neuroscience
  - organoid-intelligence
  - biocomputing
  - multi-electrode-array
---

# Cellenv envelope playground

Stack a device, lab and project policy, set a culture's health score, and plan a stimulation. The page shows
the limit in force for each item and which layer set it, every check the lab server would run before
queueing, and then each pulse going through the guard into a hash-chained audit log, which you can tamper
with to watch verification fail.

It runs the real [`cellenv-envelope`](https://github.com/cellenv/cellenv/tree/main/packages/cellenv-envelope)
Python package in your browser with [Pyodide](https://pyodide.org). What you type stays in the page: the
policies, the plan and the audit log are never sent anywhere. The page itself loads Pyodide from a public CDN
(jsDelivr), which sees the request as any web page's would.

What the page runs is a format, not just a package: `cellenv-envelope/1` is
[specified](https://github.com/cellenv/cellenv/blob/main/spec/cellenv-envelope-1/SPEC.md), with a
conformance suite of 54 cases that decides whether an implementation in any language conforms.

The numbers are format examples, not validated safety limits. Cellenv is a research and software project, validated on its simulator only, and is not for clinical use: [DISCLAIMER.md](https://github.com/cellenv/cellenv/blob/main/DISCLAIMER.md).
Source: [github.com/cellenv/cellenv](https://github.com/cellenv/cellenv) (`hf/space`). Apache-2.0.
