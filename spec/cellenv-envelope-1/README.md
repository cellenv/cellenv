# The cellenv-envelope specification

[`SPEC.md`](SPEC.md) defines `cellenv-envelope/1`: policies, decisions, the guard, and the audit chain.
The suite that decides whether an implementation conforms is
[`packages/cellenv-envelope/src/cellenv_envelope/conformance/`](../../packages/cellenv-envelope/src/cellenv_envelope/conformance). The cases ship inside the package, so they are
there in an install as well as a checkout, and the package builds without reaching outside its own folder.

```bash
pip install cellenv-envelope
cellenv-envelope conformance            # run the suite against the reference implementation
cellenv-envelope conformance --list     # what the suite covers, case by case
```

## Writing a second implementation

The envelope is the piece you want running on the device as well as the gateway, and the device speaks
whatever language its SDK speaks. So the format is specified rather than only shipped.

The cases are JSON, so port the runner, not the cases: about a hundred lines that read each file, feed the
inputs to your code, and compare.
[`conformance.py`](../../packages/cellenv-envelope/src/cellenv_envelope/conformance.py) is the reference
runner, and the same suite runs against the Python implementation in its own test run.

Say which version of the suite you pass when you claim conformance. The suite grows with cases that pin
behaviour the document already required, which is not a change to version 1.

## Scope

An envelope decides whether one stimulation may happen, and leaves a record of what it decided. It does not
schedule, queue, authorise, meter or bill, and version 1 will not grow those: a specification two people can
implement has to stay small enough to implement twice.
