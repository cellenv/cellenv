# Study forms

A preregistration is a form a lab fills in before its first run, not a file cellenv writes. Each file here
is one design as a `POST /api/v1/studies` body, with the parts only your lab can fill in left as
placeholders in angle brackets: the approval your work runs under, and the channels of your own array.

Fill one in, then register it:

```bash
curl -fsS -X POST http://127.0.0.1:8700/api/v1/studies \
  -H "Authorization: Bearer $CELLENV_TOKEN" -H 'Content-Type: application/json' \
  --data-binary @examples/studies/rest-interval.json
```

The console's **Studies** screen asks for the same fields, including the approval, and is the easier way in.

| File | The question it plans | Arms |
| --- | --- | --- |
| `rest-interval.json` | does a longer rest between trials raise the evoked response? | 200 ms (control) and 400 ms |
| `amplitude-dose-response.json` | how does the evoked response change with the amplitude? | 0.5, 1.0 (control) and 2.0 µA |
| `counting-window.json` | how much of the response falls outside a 50 ms window? | 50, 100 (control) and 200 ms |

What to change before you register one:

- **`approval`** — your board, the approval number as the board writes it, and the dates. Remove the whole
  block if your lab records approvals elsewhere; remove `expires_on` if the approval has no end date. Once
  the approval has run out, the server stops giving arms to new runs of that study.
- **`params.channels`** — the electrodes of your own array. The numbers here are the simulator's.
- **`arms[].planned_n`** — how many runs each arm is planned for. Write the number your analysis needs, not
  the number that fits in an afternoon; what you planned is fixed in the digest and your paper quotes it.
- **`title`, `question`, `hypothesis`** — in your own words. A hypothesis that could not come out false is
  not one, and registering it unchanged from this file says nothing about your culture.

Nothing in a study changes after it is registered, so a different protocol is registered as a different
study rather than edited. See [Preregistration and control arms](../../docs/concepts.md) for what the
server does with it.
