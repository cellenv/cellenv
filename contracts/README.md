# contracts/

`v1.json` records the surface this project promises not to break inside major version 1: the wire contracts
in `proto/v1`, the reason codes, and the public Python API, down to each method's parameter list.

It is not documentation of the surface — [docs/compatibility.md](../docs/compatibility.md) is that, and
[spec/cellenv-envelope-1/SPEC.md](../spec/cellenv-envelope-1/SPEC.md) specifies the policy format. This file
exists so that the promise is checked: `make contracts` compares the code against it, and a change that
would break a caller fails the build.

Additions pass. When the surface grows, `uv run python scripts/check_contracts.py --update` records it, and
the diff of this file is what a reviewer reads. Updating it to make a failing check pass is exactly what the
check is for, so say why in the pull request.
