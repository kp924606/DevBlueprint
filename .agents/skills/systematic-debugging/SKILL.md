---
name: systematic-debugging
description: Use when behavior is wrong, a test or build fails, a script crashes, a regression appears, or the root cause is unclear, including when an optional diagnostic tool is unavailable. Skip feature design and known-cause implementation unless diagnosis is requested.
---

# Systematic Debugging

```text
purpose_problem=symptoms receive speculative patches, repeated failed variants, or narrow green checks
purpose_beneficiary=developers diagnosing failures and regressions
purpose_outcome=one evidenced root cause, smallest explanatory fix, correlated RED/GREEN, and relevant regression proof
purpose_trigger_boundary=wrong behavior, failed test/build/script, regression, or unclear cause
purpose_non_goals=not feature ideation, unrelated cleanup, or permission ceremony
purpose_why_skill_not_rule_hook_command_agentsmd=diagnosis is an on-demand evidence loop; the Always contract owns completion honesty
purpose_reuse_case=application, script, configuration, integration, and test failures
purpose_owner=base-project-maintainer
purpose_review_or_retirement_signal=review after a repeated misdiagnosis or new failure class
purpose_disposition=retain
```

## Workflow

1. Reproduce the exact failure and retain the observed output.
2. Localize the smallest failing boundary. Identify who controls the failing
   action and which inputs or prerequisites you can control before it starts.
3. State one concrete evidence-backed hypothesis and one concrete disproof
   check. Change one variable at a time and compare every experiment with the
   same reproduction baseline. In a diagnosis-only or read-only trial, still
   apply this step to the supplied facts; promising to form a hypothesis later
   is not compliance. One hypothesis is one falsifiable causal claim, not an
   `A or B` bundle; test the first candidate before promoting an alternative.
   Before the experiment, name the observable counterexample, its evidence
   location, and why that observation would make the entire causal claim false.
   If the proposed result still permits the claimed mechanism, it is not a
   disproof; choose a check whose result contradicts that mechanism. Locate the
   specific causal operation and the operands or state the hypothesis says it
   affects. Correct input at a component's entry does not rule out a later
   internal rewrite: observe the actual operands at the claimed operation,
   or an equivalent-input outcome that the hypothesis rules out. Do not
   substitute a convenient upstream log for that observation. If available
   evidence cannot reach that point, name the missing observation and a safe
   next probe, or choose a claim testable at an available boundary. Raw input
   and output establish only those boundaries, not an unobserved internal path.
4. Trace and report the direct owner and likely consumers even when the request
   is diagnosis-only; identifying scope does not authorize an edit.
5. Establish RED with the same reproduction when feasible, make the smallest
   change that explains the cause, then prove GREEN and run the closest
   regression after the final edit.
6. Review the diff and report residual risk.

## Failure handling

If RED is infeasible, use the strongest honest substitute and name its limit.
Never rerun an unchanged failure just to obtain a pass. After two failed
attempts, stop that approach. State their shared assumption and test it
against the evidence. Before another attempt, name the revised hypothesis,
the changed mechanism and the observation that would disprove it. If no
such experiment is available, report the blocker and continue independent work.

When you cannot control the failing component, test whether its caller can
enforce the prerequisite before the action. Compare both paths using the
same reproduction. Report the component's behavior separately from the caller's
outcome. Rejecting a bad result proves detection. To claim prevention, show
that the prohibited action never started when the prerequisite was absent.

Preserve failed checks and the original symptom. Do not patch nearby code
without causal evidence or re-request permission for authorized safe local work.

If an optional diagnostic tool is unavailable, retain bounded raw logs or use
an equivalent safe observation path. If neither is available, keep every claim
that depends on it partial; the missing tool is never evidence of success.

## Output

Report the exact reproduction and observed result, the evidence-backed
hypothesis and its concrete disproof check, direct owner and likely consumers,
RED/GREEN when a fix was authorized, regression result, and residual risk.
Name the first bounded experiment, the single variable it changes, and how its
result will be compared with the unchanged reproduction baseline; a disproof
check or a comparison of log locations without a named changed variable is not
yet an executable diagnosis. A useful boundary experiment can keep every input
fixed and change only the invocation route (consumer path versus direct owner),
then compare both results with the same unchanged reproduction.
Separate the confirmed cause, leading hypothesis, and unavailable evidence.
Any unavailable required integration keeps the affected completion claim partial.
In a read-only procedure trial, reason from the supplied reproduction facts:
state the hypothesis, disproof, direct owner boundary, and likely consumer
categories you would hand off without claiming that the trial executed them.
Do not replace the concrete hypothesis and disproof with a future-work checklist.
The delivered diagnosis must contain populated, scenario-specific `Hypothesis:`
and `Disproof:` clauses; merely saying that a future investigation should form
them is not a diagnosis handoff. `Hypothesis:` must state one causal candidate,
while alternatives wait until that candidate is disproved. Do not join causal
alternatives with `or` inside the `Hypothesis:` clause; choose one mechanism.
Explicitly state `Confirmed cause: none` until the evidence establishes one.
