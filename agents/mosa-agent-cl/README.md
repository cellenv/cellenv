# mosa-backend-cl

Cortical Labs CL1 adapter for the Mosa SDK, and the device agent `mosa-agent-cl` that runs next to a CL1.

This package contains no Cortical Labs code. On a CL1 it calls the `cl` API that the device ships with, and your use
of the CL1 is governed by Cortical Labs' end user licence agreement (research and educational use, at the time of
writing), not by this package's license. The optional extra `cl-sim` installs Cortical Labs' simulator, `cl-sdk`,
which is licensed **CC-BY-NC-4.0** among others: non-commercial use only.

```bash
pip install mosa-backend-cl            # on a CL1
pip install "mosa-backend-cl[cl-sim]"  # off-device, with the cl-sdk simulator (non-commercial terms)
```

Not affiliated with or endorsed by Cortical Labs. Part of the [Mosa SDK](https://github.com/SVAbel/mosa-sdk). Apache-2.0.
