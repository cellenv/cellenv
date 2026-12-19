## What and why

## Checks

- [ ] `make verify` passes
- [ ] Commits are signed off (`git commit -s`, DCO)
- [ ] Docs, examples and CHANGELOG updated where users will notice the change

## Safety (if this touches policies, the guard, budgets, the audit log or an agent)

- [ ] A test fails without this change and passes with it
- [ ] No limit can be widened by a lower layer (template, project, server) than the one that set it
