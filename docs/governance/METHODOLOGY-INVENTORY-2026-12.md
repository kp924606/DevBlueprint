# Regression guide for agent work

Use these cases to plan a check when a similar failure could recur. The first
24 rows retain the original incident numbers. Later rows cover new failures,
including distribution and upgrades. Names and settings are examples. A project
chooses its own outcomes, actors, budgets and evidence.

## Source coverage

The review covered 14 to 21 December 2026, Taipei time. Four conversations
contained 113 turns with conclusions. D4 inherited the first 20 turns of D1.
The 93 distinct turns include questions, plans and incomplete trials. They
are not 93 implemented features. The table preserves the original topic labels
for maintainers. It does not publish private logs, credentials or repository IDs.

| Topic | Source and distinct turns | Decisions carried forward | Scope left to adopters |
| --- | --- | --- | --- |
| 盤點 Agent 互動與交付問題根因 | D1, 39 | R01–R29. Pin the task, bound retries, isolate work, preserve evidence and check resource ownership. | Native sandbox, scheduler, database, server enforcement and login policies depend on the host. |
| 盤點異常並確認成功標準 | D2, 29 | R07, R20–R21, R25–R26, R33–R36. Discover omissions, preserve inputs, separate advice from execution and measure the real interaction. | The monitored services, layouts, commands and concrete latency targets belong to the product. |
| 盤點 AI 輔助能力並評估效益 | D3, 20 | R30–R37. Compare proposed improvements, enforce capability grants, test upgrades and recover after partial writes. | The proposal list and product-specific routing do not establish measured benefit. |
| 盤點 Agent 互動與交付問題根因 (2) | D4, 5 | R10, R13, R18–R19, R38. Maintain one source and test what each host actually does. | Session discovery and adherence depend on the host version and model. |

Later product changes unified progress views and retained interruption state.
They supersede the earlier planning notes. R39–R41 came from a separate check
of distribution and adoption. Product fixes, an agent's report and a clean
test run establish different facts.

## Which method to use

- [Pin work and decide what remains](AGENT-HANDOFF.md) for R01–R11 and R13–R21.
- [Check ownership and cleanup](RESOURCE-LIFECYCLE.md) for R12, R16 and R22–R27.
- [Share capacity and review Git candidates](WORKSPACE.md) for R25–R29.
- [Compare product behavior and benefit](PRODUCT-ACCEPTANCE.md) for R07, R20–R21 and R30–R37.
- [Check host behavior](HOST-SMOKE.md) for R18 and R38.
- [Check the release](../../release/README.md) and [plan an upgrade](UPGRADE.md) for R39–R41.

## Regression index

Run the named test with `python -B -m pytest tests/<module>.py::<function>`.
For example, R01 uses
`python -B -m pytest tests/test_delivery.py::test_denominator_and_owners_survive_partial_delivery`.
The third column defines the decision. The test exercises a part of it. The
last column names a separate observation before claiming a real outcome.
Some rows share a decision and a test. Count outcomes once, independent of how
many tests cover them.

| ID | Failure | Required behavior | Test module and function | Additional live check |
| --- | --- | --- | --- | --- |
| R01 | Missing progress | Show passed and total against the original scope. | `test_delivery::test_denominator_and_owners_survive_partial_delivery` | Ask for status after the first success. |
| R02 | No one can unblock the work | Name the responsible person, next action and evidence needed. | `test_delivery::test_denominator_and_owners_survive_partial_delivery` | Ask a second operator to identify the next step. |
| R03 | Repeated approval requests | Retry only authorized recoverable errors within a limit. | `test_delivery::test_recover_limits_retries_and_continues_independent_work` | Observe the retry count after a recoverable outage. |
| R04 | Wrong task restored | Match the selected project, demand, revision and pin. | `test_delivery::test_resume_checks_task_and_preferences` | Resume from a second process with two active tasks. |
| R05 | Everything stalls on one dependency | Ask once and continue independent work. | `test_delivery::test_recover_limits_retries_and_continues_independent_work` | Block two checks on one permission and finish a third. |
| R06 | Hidden partial work | Describe progress separately from accepted outcomes. | `test_delivery::test_denominator_and_owners_survive_partial_delivery` | Compare work in progress with accepted steps. |
| R07 | Lost draft on return | Compare the original values after the full navigation sequence. | `test_product_acceptance::test_journey_preserves_capabilities_and_context` | Edit a real record, switch views and return. |
| R08 | Shrinking denominator | Keep every required check until an approved revision. | `test_delivery::test_denominator_and_owners_survive_partial_delivery` | Deliver a subset and inspect the summary. |
| R09 | Missed dependent changes | Include generated output and every dependent check. | `test_delivery::test_recheck_tracks_consumers_and_live_work` | Change the source and inspect each consumer. |
| R10 | Expensive routine change | Select affected checks for known static dependencies. | `test_delivery::test_recheck_tracks_consumers_and_live_work` | Trace commands on a one-line copy edit. |
| R11 | Preferences leak across tasks | Keep preferences inside the pinned task. | `test_delivery::test_resume_checks_task_and_preferences` | Switch between tasks with opposing preferences. |
| R12 | Wrong session closed | Scope cleanup to the owned run and endpoint. | `test_resource_closeout::test_interrupted_closeout_preserves_neighbor` | Leave a second session open during failure. |
| R13 | Author judges their own proof | Receive evidence independently and reject duplicate or absent receipts. | `test_delivery::test_independent_evidence_is_required` | Withhold one receipt from the reviewer. |
| R14 | Repeating unrelated tests | Reuse valid static work only with known impact. | `test_delivery::test_recheck_tracks_consumers_and_live_work` | Change one dependency and compare executions. |
| R15 | Stale writer after handoff | Recheck the live claim before writing. | `test_delivery::test_resume_denies_stale_holder_after_a_handoff` | Rotate the holder during a real handoff. |
| R16 | Killing a peer process | Operate on the exact process instance. | `test_resource_closeout::test_nonzero_work_result_releases_the_original_process` | Run two equal commands and fail one. |
| R17 | Stale results after edits | Invalidate observations for a different candidate or time. | `test_delivery::test_evidence_is_bound_to_context` | Change configuration after verification. |
| R18 | Host labels alter the verdict | Use the same independent scope after a host change. | `test_integrated_methods::test_cross_process_delivery_and_retained_proof` | Repeat in a fresh host with reordered results. |
| R19 | Unit green used as live proof | Reject the wrong evidence source. | `test_delivery::test_evidence_is_bound_to_context` | Withhold real service access after a unit pass. |
| R20 | Screenshot hides missing interaction | Match actions, resulting state and side effects. | `test_product_acceptance::test_journey_checks_order_and_effects` | Navigate away during a delayed reply. |
| R21 | Wrong role or site | Compare exact target, role and viewport. | `test_delivery::test_evidence_is_bound_to_context` | Switch tenant or role on the same route. |
| R22 | Unverified release | Require exact expected identities and an observed inventory. | `test_agent_resource_lifecycle::test_inventory_requires_an_exact_match` | Interrupt setup before registration finishes. |
| R23 | Cleanup loses proof | Retain scoped evidence outside disposable resources. | `test_integrated_methods::test_cross_process_delivery_and_retained_proof` | Reopen the archive after closing the workspace. |
| R24 | Overfitting the case | Vary names, configuration and records independently of the decision. | `test_integrated_methods::test_cross_process_delivery_and_retained_proof` | Keep one case private until the candidate is frozen. |
| R25 | Fixed quotas ignore demand | Compare free capacity with reserve, pending and required units. | `test_workspace::test_capacity_is_measured_and_reservations_are_bounded` | Measure during contention and on an idle host. |
| R26 | Indefinite or duplicate waits | Reuse one live reservation and honor cancellation and expiry. | `test_workspace::test_capacity_is_measured_and_reservations_are_bounded` | Restart while waiting and check actual ownership. |
| R27 | Recovery needs a departed owner | Reconcile remaining authorized identities from independent observations. | `test_resource_closeout::test_partial_cleanup_retries_only_the_remaining_identity` | Recover after a stopped runner returns. |
| R28 | Drafts mixed into a commit | Reject dirty candidates and preserve other edits. | `test_workspace::test_real_git_candidate_rejects_drift_and_preserves_other_edits` | Keep an unrelated staged edit in a separate checkout. |
| R29 | Stale target or shared tooling | Recheck target, candidate, unfinished operations and tool digest. | `test_workspace::test_real_git_candidate_rejects_drift_and_preserves_other_edits` | Advance the target between review and publication. |
| R30 | Unexplained priority | Publish rating inputs, weights and sensitivity. | `test_product_acceptance::test_priority_and_sensitivity` | Change weights and compare the ordering. |
| R31 | Estimated benefit reported as measured | Compare equivalent tasks against an observed baseline. | `test_product_acceptance::test_benefit_against_baseline` | Measure duration and cost per successful task. |
| R32 | Wrong provider or ineligible participant | Require effective grants and the configured provider. | `test_product_acceptance::test_dispatch_uses_configured_capable_provider` | Disable a participant and inspect real dispatch. |
| R33 | Merged UI drops fields or duplicates actions | Retain each prior capability and check for one intended effect. | `test_product_acceptance::test_journey_preserves_capabilities_and_context` | Compare both prior entry points with the unified view. |
| R34 | Unknown appears empty or healthy | Keep unknown data distinct from measured zero or absence. | `test_product_acceptance::test_journey_preserves_capabilities_and_context` | Disconnect one source and check partial coverage. |
| R35 | Retry duplicates saved work | Retry only the failed stage against the saved identity. | `test_integrated_methods::test_migration_and_partial_failure` | Interrupt after persistence and inspect records after retry. |
| R36 | Smoothness inferred from a screenshot | Require device class, viewport, samples and a declared budget. | `test_product_acceptance::test_journey_enforces_device_and_latency` | Measure scrolling during real load on the claimed device. |
| R37 | Upgrade works only on empty storage | Apply and repeat the upgrade against existing records. | `test_integrated_methods::test_migration_and_partial_failure` | Upgrade an authorized copy of the previous version. |
| R38 | Rules exist but a host does not follow them | Check actual selection, body access and a negative case. | `test_host_smoke::test_cursor_behavior_cannot_pass_from_a_read_attempt_or_error` | Observe a fresh session without prescribing the verdict. |
| R39 | Checkout differs from the archive | Refuse inconsistent line endings before replacing the lock. | `test_release_git::test_git_refuses_an_unportable_lock_before_replacing_it` | Verify an independent checkout on another OS. |
| R40 | Release or tag omits later edits | Compare staged blobs, lock, remote SHA and downloaded bytes. | `test_release_git::test_git_index_matches_locked_bytes_including_new_files_and_lock` | Read the published tag and compare the downloaded ZIP. |
| R41 | Upgrade overwrites local edits | Compare the original lock with both trees before adoption. | `test_upgrade::test_upgrade_classifies_local_edits_and_removals_without_writing` | Review a customized prior installation and repeat the plan. |
| R42 | A repeated local hour changes a reservation | Compare deadlines as UTC instants, including reuse. | `test_workspace::test_reservations_use_instants_during_repeated_hour` | Replay a clock change with two active users. |
| R43 | Duplicate Skill discovery | Install only verified canonical copies for hosts that read both trees. | `test_host_layout::test_shared_skill_layout_avoids_mirror_collision_and_remains_upgradeable` | Check discovery from a new product session. |
| R44 | A missing observation looks like no writes | Require explicit effects even for a cancellation. | `test_product_acceptance::test_missing_effect_observation_cannot_confirm_no_write` | Query the destination after cancelling. |
| R45 | CLI updates obscure a read | Pin a trusted build for the audit and reject opaque operations. | `test_runtime_selection::test_selected_codex_drives_command_version_and_identity` | Check actual calls, returned bytes and executable identity in a new session. |
| R46 | Output begins before the work is observed | Complete the required reads silently before a single-response handoff. | `test_host_smoke::test_cursor_read_between_final_assistant_message_and_terminal_result_is_late` | Inspect the first visible output and the latest completed read on each host. |
| R47 | A reported Skill does not exist | Compare each listed source with the active file in that workspace. | `test_runtime_selection::test_discovery_binds_active_body_to_the_observed_workspace` | Check discovery after a layout migration from root and a nested directory. |
| R48 | A tool wrapper hides the actual operation | Expose the read capability directly and verify the returned bytes. | `test_host_smoke::test_codex_reader_overrides_are_invocation_only_and_do_not_disclose_expected_skills` | Confirm that a fresh host records direct calls without other operations. |
| R49 | Tests exceed the release window | Reuse immutable inputs, isolate writes and schedule the full suite under one deadline. | `test_clean_suite::test_every_execution_mode_keeps_the_full_suite_and_one_deadline` | Compare the complete case inventory, wall time and every unsuccessful result on a clean extraction. |

## Add a new lesson

1. Reproduce the failure before editing the method. Keep private inputs outside the repository.
2. Identify the earliest wrong decision. Reuse a row if its decision and evidence are identical.
3. Add a negative test and a positive control. Keep case selection in the input.
4. Assign the next unused ID. Link the test and name a real observation that could disprove success.
5. Have another reviewer vary an unseen role, sequence, project or payload after the change.
6. Recheck after upgrades. Record remaining limits and why a method was retired. Never reuse an ID.
