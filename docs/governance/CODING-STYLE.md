# Shared coding style for DevBlueprint adopters

This document is the shared agent-facing coding style. It does **not** install a
universal linter or generate multi-stack toolchains.

## Principles

1. Prefer the product's existing owner for format／lint／test.
2. Execute whatever `.project-profile.json` declares in `test_commands`.
3. The same linter is **not** mandatory for every product.
4. Do not encode project-name or project-id special cases into style tools.
5. Reject style violations with the product's real commands; do not weaken
   checks to force green.

## Baseline expectations

- Match surrounding file style (imports, naming, error handling).
- Keep diffs minimal and mapped to the requested change plus necessary consumers.
- Prefer standard library unless the product already owns another dependency.
- On Windows and POSIX, avoid hard-coded machine-local paths in committed files.

## Product-native verification

Derived products should keep `test_commands` pointing at their real checks, for
example:

```json
{
  "test_commands": [
    "python tools/stylecheck.py",
    "python -m pytest -q"
  ]
}
```

Bootstrap and adoption preserve existing Rules／Skills／owners; style adoption
must not overwrite an existing service's rule inventory to match the base empty
Rule set.
