# Tool design checklist (from what happened on Day 16)

## Description
- [ ] Says what it does, when to use it and what comes back.
- [ ] Measured with prompts that were not used to write it.
- [ ] I do not rely on "do not use it for ..." alone.

## Arguments
- [ ] Tenant, user, paths' root, URLs and keys come from code, never from the model.
- [ ] Every string has a length or a pattern; every number has limits.
- [ ] Unknown arguments are refused.

## Reach
- [ ] If the model asked for the worst allowed value, would that be acceptable?
- [ ] Write or delete tools: idempotent, or confirmed by a person.

## Results and errors
- [ ] Small; a cut is stated.
- [ ] Outside data is validated for shape **and**, where possible, for sensible values.
- [ ] Errors carry no secrets, and the hint does not invite useless retries.

## Running
- [ ] A time limit, a round limit and a calls-per-round limit.
- [ ] Every decision and call is logged without personal text.
