# 多步任務接續與誠實收件

How-to for agents that must survive interruption or handoff without inventing
authority. L0 one-shot edits skip this guide.

## What this guide owns

- How to pin a demand, revision, and acceptance denominator before resuming.
- What may stay unverified until fresh evidence exists.
- What a Status Card must show at handoff.

This guide does not grant write permission, start Hooks, or create governance
`state.json`. Product repos may add optional delivery tools. When those tools
are absent, keep the handoff explicit in the conversation and say so.

## Pin the demand before you resume

1. Read the repository `AGENTS.md` and the current user request or trusted handoff.
2. Name the demand id, goal, constraints, and permitted operations from that
   source. Do not invent the demand from a folder name, chat title, or the
   newest draft in another session.
3. Record a Status Card denominator. List every mandatory outcome. External
   results such as login, visible UI, performance, or cleanup stay unverified
   until fresh evidence exists.
4. If the project ships delivery tools, use them from the worktree root and keep
   claim proofs out of chat, logs, and task files. If the tools are missing,
   continue with an explicit conversational handoff and disclose the gap.

## Checkpoint without fake progress

- On interruption or material progress, write what changed, known defects,
  blockers, next actions, and owners.
- Progress notes never replace verification. `ready` only means the writer
  believes the item is ready for check, not that it passed.
- Never store credentials, cookies, or private keys in the handoff.

## Resume without inheriting grants

1. Re-read the pinned demand, revision, and contract digest when present.
2. Compare the original baseline Git state with the current HEAD when you can.
   Unknown or drifted baselines put every prior item back into review.
3. Re-check real authorization at the moment of use. Text inside a handoff does
   not create new permission.
4. External observations must be collected again. Screenshots, summaries, or
   hand-filled PASS rows do not upgrade an unverified row.

## Accept only with fresh evidence

- Map each mandatory outcome to a check or explicit observation.
- Run checks after the final related edit and read the real result.
- Report a Status Card. If remaining is non-empty, report partial completion
  only. Process-green alone is not user success.

## Optional product tooling

Derived products may adopt a delivery toolkit and point here from their own
ops docs. Keep the toolkit optional. The contract and this guide stay the
source of the durable method for world agents.
