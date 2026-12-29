# Credit and citation

[English](ATTRIBUTION.md) | [한국어](ATTRIBUTION.ko.md)

What the licences require of you, and what we only ask. This page explains; it adds no condition to any licence, and
where it differs from a licence the licence is right. It is not legal advice.

## Which licence covers what

| Part | Licence |
|---|---|
| Packages, server, console, device agent, scripts, examples | [Apache-2.0](LICENSE) |
| The `cellenv-envelope/1` specification and its conformance suite | Apache-2.0 |
| Documentation | Apache-2.0 |
| Datasets [sim-runs](https://huggingface.co/datasets/cellenv/sim-runs) and [sim-evoked](https://huggingface.co/datasets/cellenv/sim-evoked) | [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/) |
| Dataset [envelope-conformance](https://huggingface.co/datasets/cellenv/envelope-conformance), [gateway-signing-conformance](https://huggingface.co/datasets/cellenv/gateway-signing-conformance), model [sim-evoked-baseline](https://huggingface.co/cellenv/sim-evoked-baseline) | Apache-2.0 |
| The name "Cellenv" and the logo | Not licensed with the code: [TRADEMARKS.md](TRADEMARKS.md) |

Results you produce with Cellenv are yours. No licence here reaches them.

## What the licences require

| If you | You must |
|---|---|
| Run Cellenv yourself, changed or not, including as a service others reach over a network | Nothing, as long as you hand nobody a copy. The console's files are a copy once other people's browsers load them, so keep the notices that ship with them |
| Pass on Cellenv or something built from its code (a package, an image, a device, a fork) | Include [LICENSE](LICENSE), keep the copyright and attribution notices, carry the text of [NOTICE](NOTICE), and say in changed files that you changed them (Apache-2.0, section 4) |
| Copy or adapt the text of the specification, the documentation or the conformance cases | The same as for code |
| Implement `cellenv-envelope/1` from the specification in code of your own | Nothing. A licence covers the text, not the idea |
| Share the CC-BY-4.0 datasets, or something adapted from them | Credit Cellenv, link the source and the licence, and say whether you changed the data |

## What we ask

None of this is a condition of use.

- **In a paper, a thesis or a preprint**, cite the version you ran. [CITATION.cff](CITATION.cff) has the details, and
  GitHub's **Cite this repository** button turns it into APA or BibTeX. `cellenv --version` prints the version.
  The DOI there, [10.5281/zenodo.25771076](https://doi.org/10.5281/zenodo.25771076), stands for every version and opens the newest. From 1.0.0 each release also
  has a DOI of its own, listed on that page; use it when a journal wants the exact version.
- **In a methods section**, give the policy digest and the envelope version as well; `cellenv show <run>` prints the
  digest. For example: "Stimulation was checked against policy digest `9f2c…` under cellenv-envelope/1 (Cellenv 0.4.0)."
- **In a product, a service or a repository**, one line in the about page, the documentation or the README:

  > Built with [Cellenv](https://github.com/cellenv/cellenv).

- **In another implementation of the envelope**, name the specification and the version of the suite you pass:

  > Implements [cellenv-envelope/1](https://github.com/cellenv/cellenv/blob/main/spec/cellenv-envelope-1/SPEC.md).

- **With a dataset**, this line also meets what CC-BY-4.0 requires, if you add what you changed and keep any copyright
  or disclaimer notice that came with the original:

  > Data: [cellenv/sim-runs](https://huggingface.co/datasets/cellenv/sim-runs) by the Cellenv project,
  > [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/).

The data is simulated. Please keep that word when you describe it. Credit should not suggest that the project endorses
your work or that Cellenv has been validated on hardware ([DISCLAIMER.md](DISCLAIMER.md)).
