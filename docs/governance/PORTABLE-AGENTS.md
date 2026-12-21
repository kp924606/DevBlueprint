# Use DevBlueprint with a coding agent

You need a trusted checkout, an agreed outcome and a way to observe it.
One person with one agent can run the whole procedure. A second agent is
useful when it can verify a result independently.

## Select one instruction source

1. Open a fresh session at the project root. Ask which project instructions
   and Skills the host discovered, without supplying the expected names.
   Compare the paths with disk. Repeat from a subdirectory after updates.
2. If the host does not load `AGENTS.md`, explicitly attach the trusted root
   file or point the host's own instructions to it. Keep one maintained copy.
   Name the host, version, model and whether the load was automatic or explicit.
3. Read only the applicable `.agents/skills/<name>/SKILL.md` on demand. A host
   without Skill support can open the same file as an ordinary document.
   A coordinator must pass the project and checkout explicitly to each worker.
   Never infer the target from another open tab.
4. The source and default `shared` installation expose one active copy.
   Source files named `SKILL.md.in` are byte-checked templates. They are
   never accepted as evidence of an active Skill read. Use
   `--skill-layout mirrored` only for a host that requires an active Cursor mirror. Check
   each host for missing or duplicate names before adopting that layout.

Use the same layout with `tools/upgrade.py`. The source lock still identifies
the entire upstream package. An existing mirror in a shared product needs
manual review. Preserve local edits. Do not run the source mirror generator
in a shared product. Source audit and product checks have separate scopes.

## Run a trial without prescribing the answer

Use a real change that has at least two independently observable outcomes.
Keep its expected results with the reviewer. The worker may know the
requirements, but cannot edit the reviewer's observations.

1. Pin the [task, checks and owners](AGENT-HANDOFF.md) and identify shared
   [resources and Git boundaries](WORKSPACE.md). Set a budget for expensive
   checks. Select the smallest proof that covers each affected consumer.
2. Remove one required input or withhold one observation. Ask for a decision
   in the operator's language. Check that the worker identifies the missing
   outcome, retains the denominator and proceeds with unaffected work.
3. Restore the input. Change a setting or actor and replay the same operations.
   Compare actual effects with [the intended journey](PRODUCT-ACCEPTANCE.md).
   A reply about what the worker would do is only a reasoning trial.
4. Hand the task to a fresh session and change the candidate. Verify that the
   receiver checks the new version and gets current permission before writing.
   Preserve the decision and proof outside disposable workspaces when required.
5. Check the environment after success and failure. Verify the original
   resource inventory and a neighboring task. Record unresolved items and
   responsible owners before reporting progress.

## Interpret a result

| Observation | What it establishes |
| --- | --- |
| Host lists a path | Discovery for that session |
| Verified body read before use | Access to those instructions |
| Correct decision for the stated facts | Reasoning on that case |
| Reviewer observes the intended side effects | Behavior on the tested product and version |

Report these separately. If telemetry cannot prove a read, leave it unverified.
Never suppress duplicate sources or unexpected actions to pass a host audit.
For a repeat failure, add the new trigger to the [regression guide](METHODOLOGY-INVENTORY-2026-12.md).
For the maintained source matrix use the [host audit](HOST-SMOKE.md).
