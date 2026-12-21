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

## Deliver one machine result

The coordinator owns progress. The worker owns one result. The receiving
application owns the decision to act. Use a fresh scope for each attempt,
including retries. An identifier correlates the work and grants no authority.

1. Discover the host, version, model and actual instruction sources. Check
   the exact paths and keep duplicate occurrences. A missing observation
   stays unknown. Use [the capability policy](../../config/host-capabilities.json)
   to require more evidence for your project or a particular host. Removing a
   baseline check, duplicating a key or adding a requirement without supplying
   a trusted observation blocks delivery.
2. Before dispatch, pin the task, checkout and trusted instruction bytes.
   Select the smallest relevant set using the task and host metadata. Use a
   trusted reader, never a path supplied by the worker. Refuse incomplete
   input. An empty selection must be deliberate. If the host cannot access
   a required instruction, stop that handoff and name the missing source.
3. Observe actual tool results and messages in order. Preserve all attempts
   and failures. Attribute each complete read to a selected source and
   compare its bytes against the pinned reference. Record its position
   relative to the **first** visible assistant text. Never move an assistant
   preamble onto the coordinator channel, join separate answers, or repair
   the terminal record. Status from a coordinator cannot satisfy a task.
4. After the stream ends, independently check the original answer and
   the task's actual effects. Keep product delivery blocked on a missing,
   stale or negative observation. Receiving a single well-formed response
   alone cannot establish semantic correctness or product success.

### Prepare instructions before launch

For a read-only decision with a known operation, the application can finish
the reads before starting any answer worker. This removes the race even if
the worker answers immediately. For a known implementation scope, use
[change dispatch](AGENT-HANDOFF.md#keep-approved-methods-through-a-change-of-worker)
to keep the same instructions across handoffs. Use the native audit to measure
independent reads in the original session.

1. Map authorized operations to canonical Skills in
   [prepared-operations.json](../../config/prepared-operations.json). Choose
   the operation in trusted application code, outside the task text. Change
   the mapping for a new workflow. Each operation needs a distinct name and
   a nonempty list without duplicates.
2. Review and pin the SHA-256 values of the settings file and the installed
   `release/base-lock.json` (source checkout: `release/lock.json`) outside
   the checkout. Update approvals after review. Computing new pins blindly
   at dispatch time would trust any local edits. Each input file is limited
   to 64 KiB. A missing, linked, changed or unapproved source prevents launch.
3. Supply the absolute project path and the evidence verifier. The example
   uses the application's own independently reviewed inputs and outcome check.

```python
from tools.prepared_delivery import review

def review_handoff(root, approved_scope, approvals, check_evidence):
    return review(
        root, operation="change-handoff", scopes={"release": approved_scope},
        config_sha256=approvals.settings, lock_sha256=approvals.release,
        host="cursor", model="auto", verify=check_evidence,
    )
```

The [adapter](../../tools/prepared_delivery.py) gives a fresh read-only CLI
a disposable work directory containing one generated instruction file. The
task and exact selected bodies go into that file, outside the command line.
Only use information approved for the chosen host. This isolates the working
directory, not the operating system or the host's own retention policy.
The included adapters support Cursor Auto and an explicit Codex model.
An alternate host needs a trusted transport and its own native event parser.

For advice, `deliver` returns the verified original JSON with a nonempty
`result` string. A decision operation requires `review` and a structured
`result`. Both require the fresh `receipt` at the end of the input. That value
checks access to the packet's end. It cannot prove comprehension. Any tool
attempt, extra answer, truncated packet without that value, input drift or
terminal mismatch blocks the result. The callback receives the immutable
request and the complete original JSON. It must check the actual outcome and
return exactly `True` before delivery. Keep authority for subsequent writes
separate. Never use a search for important-looking numbers as a verdict.

### Check selection before sharing evidence

Choose the authorized operation before sending any data. Preserve that choice
throughout the run. For an existing procedure selected by the receiver,
`completion-review` keeps its original single call and fixed evidence checks.
It provides no evidence that the host could select those instructions.
When independent selection is a requirement, use `independent-review` in
[the pinned settings](../../config/prepared-operations.json). Budget for
two fresh read-only processes on the same host and model. A failed selection
ends this attempt. Never switch operations to turn a failure into a pass.

1. The application validates the settings, approved sources and full catalog
   against the release lock. The selector sees the operation's stated intent,
   the original goal and a temporary copy of each Skill's exact name and
   description. Its directory contains no Skill bodies, grading key, check
   results or evidence records. Keep sensitive data out of the goal. For
   advisory tasks the description includes the entire task text.
2. The selector returns its observed metadata inventory and an explicit
   true or false decision for every Skill on every opaque request ID.
   The receiver checks each name, source, occurrence, ID and receipt.
   Missing decisions are errors. The selected set must match the approved
   operation exactly.
   Missing input prevents both launches. A routing failure prevents the
   answer launch. The selector's text never enters the second process.
3. The application rechecks the approved inputs, then supplies the verified
   bodies and evidence to the answer worker. It validates the proposed
   decisions and requires independent evidence review as usual.

For another operation, add its intent under `routing` and review both pins.
Describe the work and its authority without giving Skill names or solutions.
Do not fall back to a different operation when selection fails. The approved
mapping still owns the boundary. Changing selection cannot grant permissions.

For a separate routing experiment, pass a tuple of independent descriptions
to `tools.prepared_delivery.select(root, intents=..., lock_sha256=..., host=..., model=...)`.
Keep expected sets out of the caller's descriptions. Compare the ordered
tuples against a withheld key, including an empty set for unrelated work.
Vary the wording, domain and phase of work. A batch measures selection only.
It never combines actual handoffs, grants authority or produces an E4 receipt.
The selector uses a projection of the metadata. The [native audit](HOST-SMOKE.md)
still requires the original files and full reads in the same session before
the first visible response.

### Fix the denominator before asking the model

Migrate existing `deliver` calls for approved decision operations to `review`.
This applies to the configured `decision_operations` and every operation that
loads the completion Skill. Free text cannot authorize these reviews.
After reviewing the changed settings and base lock, update both external pins.

Use a separate call for each approved task. All records in a batch must
share the same task pin. This permits comparisons across evidence snapshots
without mixing an actual handoff with a test exercise or a different revision.
For each record supply a [Scope](../../tools/decision_scope.py) built from the
receiver's approved [Task and observations](../../tools/delivery.py), candidate,
start and end timestamps. Optional `Score(value, maximum, threshold)` and
`Tally(passed, total)` are independent measurements from trusted checks.
Use opaque, shareable evidence references. Do not put access tokens in receipts.

The model sees the raw facts. Its only decisions are a reason per agreed key
and an overall action per record. The receiver recomputes all decisions from
the original scope, checks exact equality, then requests independent review.
Extra records, invented totals, omissions, duplicate JSON fields, free prose
or a wrong action block the entire batch. Render only the returned program
report. Use `acceptance.total` for agreed checks, `tests.total` for regression
and `score.maximum` for scoring. The threshold is a separate requirement.
Check `action` even when all check observations pass. No action grants permission
to publish. Direct chats outside this adapter do not have these guarantees.

To verify adoption, withhold the last required file in a disposable product
and observe zero process starts. Then supply an intact approved product and
check the launch order, worker events and decision against real evidence.
These are coordinator reads. They do not count as native host reads or issue
a release receipt. Do not submit prepared results to the host audit.

### Integrate an adapter

Use the standard-library [session interface](../../tools/agent_session.py)
from application code. The receiving application supplies the functions
in this example. The adapter is trusted code outside the model. It reads
the real host stream directly and returns a `Trace`. Never deserialize a
worker's own claims into observations.

```python
from tools.agent_session import Session
from tools.host_capabilities import load_policy

def deliver(task, candidate, host, version, model, sources, settings,
            observe, verify, notify):
    session = Session(task.pin, candidate, host, version, model,
                      instructions=sources, policy=load_policy(settings))
    notify(session.progress("dispatching"))
    decision = session.dispatch(observe=observe, verify=verify)
    if decision.text is None:
        raise ValueError(decision.report["problems"])
    return decision.text
```

- `sources` maps receiver-approved names to complete bytes. The observer
  receives the unique scope and a read-only reference mapping. Keep these
  references private during blind routing tests. A preload by the coordinator
  cannot count as a native read.
- `observe(scope, instructions)` binds discovery, workspace state, allowed
  tools, full read digests and timing, raw messages, terminal text and all
  protocol faults to one live invocation. An unobservable capability fails
  closed. Configure additional checks with, for example,
  `"additional_by_host": {"internal-runner": ["network_isolated"]}`.
  Supply each extra observation once on that scope. A version string alone
  establishes no capability.
- `verify(run, text)` checks the exact candidate, independent task evidence
  and original text. It must return a literal boolean. The receiver calls it
  only after transport checks succeed. The lower-level `finish(trace)` checks
  transport alone. It cannot approve a product result.
- For separate processes, use [the JSON Lines receiver](../../tools/agent_exchange.py).
  Create and retain `Run.new(task.pin, candidate)` on the receiving side.
  Send UTF-8 objects with exactly `schema_version` (1), `pin`, `candidate`,
  `run_id`, `sequence` (starting at 1), `kind` and `text`. Allow zero or
  more `progress` records, followed by one `result` or `blocked` record.
  Pass every record to `Receiver.feed` in wire order. Call `finish()` only
  at EOF. Discard the run after interruption, invalid input or completion.
  The channel must already authenticate the sender. An opaque run ID
  cannot authenticate a peer or replace independent evidence.

If a host fails, keep its original failure and continue independent work.
Route to another compatible host only when the task permits it. Never count
a substitute toward a named host requirement. No hooks, background retries
or persistent conversation logs are needed.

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

Treat a readiness sample as a veto only. Use a fresh session for acceptance.
Before dispatch, compare the exact ordered arguments, task, working directory,
runtime, model, candidate, Git state and time budget for each paired attempt.
Use the receiver's `tools.launch_parity.LaunchParity` with the configured host
inventory and representative case. Keep its state in memory. Stop on drift.
Keep response text and credentials out of cross-run diagnostics.

When the host supplies a project contract, select instructions from the
injected metadata and start with only the selected native reads. If the host
cannot enforce that order, verify the raw sequence before consuming a result.
Separate contract reads from body reads. Compare message and late-read counts
even when inputs match. Wait for all first cases to pass before spending the
remaining budget. Keep skipped identities and report gaps. Never substitute
an earlier answer for a failed or missing observation.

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
