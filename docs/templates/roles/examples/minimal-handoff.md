# Minimal isolation handoff (Codex → Cursor Auto)

## Scenario

A tiny CLI feature is decided: print a greeting flag. Security grade and UI pack
remain unresolved and must **not** block this CLI slice.

## Codex (SA／SD brief)

1. Confirm greeting flag is decided in requirements.
2. Mark UI pack + security-grade expansion as unresolved.
3. Hand off to Cursor Auto PG with: allowed files, forbidden expansion, and the
   dependent-pause note for unresolved items.

## Cursor Auto (PG)

1. Implement only the greeting flag in the CLI owner.
2. Run product `test_commands`.
3. Do not touch UI or security docs beyond noting they remain unresolved.

## Negative evidence (unresolved only pauses dependents)

- **Paused dependents:** any UI screen work, security-grade deployment claims.
- **Not paused:** CLI greeting implementation and its unit test.
- Observable proof: PG delivery lists UI／security as unverified/paused while
  CLI test_commands still ran and reported results.
