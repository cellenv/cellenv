# What the records mean

<!-- Written by scripts/docs/gen_terms.py from cellenv/terms.json. Do not edit by hand. -->

The words a run is described with, how they relate, and which public vocabulary each one matches. The console
shows the same map with the values of a run on it (**Ontology** page), and `cellenv terms <name>` explains one of them.
None of it reaches the guard: see [Concepts](concepts.md#what-a-culture-is-and-what-a-field-means).

## A run and what it is related to

```mermaid
flowchart LR
  run["run"]
  culture["culture"]
  template["template"]
  device["device"]
  policy["policy"]
  request["requested pulses"]
  species["species"]
  cell_line["cell line"]
  cell_type["cell type"]
  health["health"]
  run -- was done on --> culture
  run -- followed --> template
  run -- used --> device
  run -- was limited by --> policy
  run -- asked for --> request
  culture -- is of --> species
  culture -- was grown from --> cell_line
  culture -- contains --> cell_type
  culture -- was scored --> health
  health -- can narrow --> policy
  policy -- decides on --> request
```

## What becomes of a requested pulse

Every pulse in a column is exactly one of those it points to, so the counts add up.

```mermaid
flowchart LR
  request["requested pulses"]
  admitted["admitted pulses"]
  denied["denied pulses"]
  delivered["delivered pulses"]
  failed["failed pulses"]
  unconfirmed["unconfirmed pulses"]
  request --> admitted
  request --> denied
  admitted --> delivered
  admitted --> failed
  admitted --> unconfirmed
```

## The words

| Word | Meaning | Matches | In a result |
| --- | --- | --- | --- |
| run | One execution of a template on one culture. Everything a result package says is about one run. | close to assay, [OBI:0000070](http://purl.obolibrary.org/obo/OBI_0000070) | `started_at`, `ended_at`, `t_s` |
| culture | The living cells in one dish. A simulated run names a virtual one, and no cells were involved. | close to cell culture, [OBI:0001876](http://purl.obolibrary.org/obo/OBI_0001876) | `culture` |
| species | What the cells come from, as the lab stated it. | identifiers from NCBITaxon | `culture.species` |
| cell line | The line the culture was grown from, as the lab stated it. A lab's own line has no public identifier. | identifiers from RRID | `culture.cell_line` |
| cell type | What kind of cells they are, as the lab stated it. | identifiers from CL | `culture.cell_type` |
| health | A score from 0 to 1 for the state of a culture. A policy may narrow its limits as it falls. | [cellenv:CultureHealth](#culturehealth) | `safety.health` |
| template | The written procedure the run followed, with a version. The same template and values can be run again. | close to protocol, [OBI:0000272](http://purl.obolibrary.org/obo/OBI_0000272) | `template` |
| device | What stimulated and recorded: hardware, or the simulator. | related to multi-electrode array plate, [OBI:0003808](http://purl.obolibrary.org/obo/OBI_0003808) | `device` |
| policy | The numeric limits in force for a run: the intersection of the lab's, the device's and the template's. | [cellenv:Policy](#policy) | `safety.policy` |
| requested pulses | A stimulation pulse a template asked for. The guard admits or denies each one. | [cellenv:PulseRequest](#pulserequest) | `width_us`, `amplitude_ua` |
| admitted pulses | A stimulation pulse the guard allowed. Its charge, both phases, counts against every budget, delivered or not. | [cellenv:AdmittedPulse](#admittedpulse) | `total_charge_nc`, `stim` |
| denied pulses | A stimulation request the guard refused. It never reached the device. | [cellenv:DeniedPulse](#deniedpulse) | `safety.denied`, `deny` |
| delivered pulses | An admitted pulse whose delivery the device's software reported. | [cellenv:DeliveredPulse](#deliveredpulse) | `safety.delivered_charge_nc`, `stim_delivered` |
| failed pulses | An admitted pulse on which the device raised an error. Some or all of it may have been delivered. | [cellenv:FailedPulse](#failedpulse) | `safety.failed`, `stim_failed` |
| unconfirmed pulses | An admitted pulse with no word from the device, because the process stopped during it. | [cellenv:UnconfirmedPulse](#unconfirmedpulse) | `safety.unconfirmed` |
| charge | Charge a pulse moves, both phases counted, summed over its channels: 2 times amplitude times width times channels. | [cellenv:PulseCharge](#pulsecharge) | `charge_nc` |

A *close* match means nearly the same thing. A *related* one is a neighbouring idea, not the same.

## Defined by Cellenv

No ontology Cellenv uses has a term for these.

### PulseRequest

`cellenv:PulseRequest`: A stimulation pulse a template asked for. The guard admits or denies each one.

### AdmittedPulse

`cellenv:AdmittedPulse`: A stimulation pulse the guard allowed. Its charge, both phases, counts against every budget, delivered or not.

### DeliveredPulse

`cellenv:DeliveredPulse`: An admitted pulse whose delivery the device's software reported. Broader: Actuation, [sosa:Actuation](http://www.w3.org/ns/sosa/Actuation).

### FailedPulse

`cellenv:FailedPulse`: An admitted pulse on which the device raised an error. Some or all of it may have been delivered.

### UnconfirmedPulse

`cellenv:UnconfirmedPulse`: An admitted pulse with no word from the device, because the process stopped during it.

### DeniedPulse

`cellenv:DeniedPulse`: A stimulation request the guard refused. It never reached the device.

### Policy

`cellenv:Policy`: The numeric limits in force for a run: the intersection of the lab's, the device's and the template's.

### CultureHealth

`cellenv:CultureHealth`: A score from 0 to 1 for the state of a culture. A policy may narrow its limits as it falls.

### PulseCharge

`cellenv:PulseCharge`: Charge a pulse moves, both phases counted, summed over its channels: 2 times amplitude times width times channels.

## Cell types known by name

Indented under what each is a kind of, in the Cell Ontology.

- neural cell, [CL:0002319](http://purl.obolibrary.org/obo/CL_0002319)
    - neural stem cell, [CL:0000047](http://purl.obolibrary.org/obo/CL_0000047)
    - neuron, [CL:0000540](http://purl.obolibrary.org/obo/CL_0000540)
        - glutamatergic neuron, [CL:0000679](http://purl.obolibrary.org/obo/CL_0000679)
        - GABAergic neuron, [CL:0000617](http://purl.obolibrary.org/obo/CL_0000617)
        - dopaminergic neuron, [CL:0000700](http://purl.obolibrary.org/obo/CL_0000700)
        - cholinergic neuron, [CL:0000108](http://purl.obolibrary.org/obo/CL_0000108)
        - serotonergic neuron, [CL:0000850](http://purl.obolibrary.org/obo/CL_0000850)
        - motor neuron, [CL:0000100](http://purl.obolibrary.org/obo/CL_0000100)
        - sensory neuron, [CL:0000101](http://purl.obolibrary.org/obo/CL_0000101)
        - pyramidal neuron, [CL:0000598](http://purl.obolibrary.org/obo/CL_0000598)
        - cerebral cortex neuron, [CL:0010012](http://purl.obolibrary.org/obo/CL_0010012)
            - cortical interneuron, [CL:0008031](http://purl.obolibrary.org/obo/CL_0008031)
            - hippocampal neuron, [CL:0002608](http://purl.obolibrary.org/obo/CL_0002608)
    - glial cell, [CL:0000125](http://purl.obolibrary.org/obo/CL_0000125)
        - astrocyte, [CL:0000127](http://purl.obolibrary.org/obo/CL_0000127)
        - oligodendrocyte, [CL:0000128](http://purl.obolibrary.org/obo/CL_0000128)
        - microglial cell, [CL:0000129](http://purl.obolibrary.org/obo/CL_0000129)

## Species and cell lines

A species that disagrees with one of these lines is refused. Any other line is kept as typed.

| Cell line | Also called | Identifier | Species |
| --- | --- | --- | --- |
| KOLF2.1J |  | [RRID:CVCL_B5P3](https://www.cellosaurus.org/CVCL_B5P3) | Homo sapiens, [NCBITaxon:9606](http://purl.obolibrary.org/obo/NCBITaxon_9606) |
| GM25256 | WTC-11, WTC11 | [RRID:CVCL_Y803](https://www.cellosaurus.org/CVCL_Y803) | Homo sapiens, [NCBITaxon:9606](http://purl.obolibrary.org/obo/NCBITaxon_9606) |
| WA01 | H1 | [RRID:CVCL_9771](https://www.cellosaurus.org/CVCL_9771) | Homo sapiens, [NCBITaxon:9606](http://purl.obolibrary.org/obo/NCBITaxon_9606) |
| WA09 | H9 | [RRID:CVCL_9773](https://www.cellosaurus.org/CVCL_9773) | Homo sapiens, [NCBITaxon:9606](http://purl.obolibrary.org/obo/NCBITaxon_9606) |
| SH-SY5Y |  | [RRID:CVCL_0019](https://www.cellosaurus.org/CVCL_0019) | Homo sapiens, [NCBITaxon:9606](http://purl.obolibrary.org/obo/NCBITaxon_9606) |
| Neuro-2a | N2a | [RRID:CVCL_0470](https://www.cellosaurus.org/CVCL_0470) | Mus musculus, [NCBITaxon:10090](http://purl.obolibrary.org/obo/NCBITaxon_10090) |
| PC12 | PC-12 | [RRID:CVCL_0481](https://www.cellosaurus.org/CVCL_0481) | Rattus norvegicus, [NCBITaxon:10116](http://purl.obolibrary.org/obo/NCBITaxon_10116) |
