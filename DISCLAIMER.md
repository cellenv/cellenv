# Disclaimer

한국어: [DISCLAIMER.ko.md](DISCLAIMER.ko.md)

## What this project is

Cellenv is an independently developed open-source project, for research and software development. It is not
an official project of, and does not represent the position of, any employer or institution.

## What has been established, and what has not

The current version has been validated **on the built-in simulator only**. Compatibility with physical
hardware, accuracy, reliability and biological safety have **not** been established. Everything in this
repository that describes behaviour on a device describes a design goal, not a measured result; the roadmap
([ROADMAP.md](ROADMAP.md)) says which validation is still outstanding.

The policy values in `examples/`, in the documentation and in the Hugging Face playground are **format
examples**. They show what a policy file looks like and how the envelope stacks one, and they are not
validated biological safety limits for any device, culture or protocol. A number from this repository is not
a number to stimulate with.

## Intended use

This project is not intended for clinical use, or for the diagnosis, treatment or prevention of disease.

Using it with real hardware or biological material remains the user's responsibility, under applicable law,
their institution's research-ethics requirements and approvals, and the hardware manufacturer's own terms and
safety requirements. Cellenv's safety envelope is a software check on top of those; it does not replace any
of them, and it does not replace a researcher's judgement.

## Hardware vendors

This repository contains no vendor SDK code, documentation or examples, and redistributes no vendor
software. Device adapters are separate packages under their vendor's own terms
([docs/writing-backends.md](docs/writing-backends.md)).

Unless a page says otherwise in so many words, this project is not affiliated with, endorsed by, certified by
or officially supported by any hardware manufacturer. Hardware and vendor names belong to their owners
([TRADEMARKS.md](TRADEMARKS.md)).

## Warranty

The software is distributed under the Apache License 2.0 on an "AS IS" basis, without warranties or
conditions of any kind, express or implied, to the extent applicable law permits. See [LICENSE](LICENSE).
