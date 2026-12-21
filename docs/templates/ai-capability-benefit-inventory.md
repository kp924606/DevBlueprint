# AI capability and benefit inventory

How-to template. Copy into a product docs path before claiming AI assistance
value. Follow the [product acceptance guide](../governance/PRODUCT-ACCEPTANCE.md).
Fill every row that the success criteria require. Leave gaps explicit.

## 1. Scope

| Field | Value |
| --- | --- |
| Product surface | |
| Operator roles | |
| Baseline and candidate versions | |
| Configuration, tenant scope, and devices | |
| Success criteria under test | |
| Inventory date | |
| Inventory owner | |

## 2. Capability inventory

List each triggerable capability. Settings that exist but cannot fire stay in
the limits column.

| Capability id | How a user triggers it | Model or tool used | Limits / fail-closed cases | Evidence of live path |
| --- | --- | --- | --- | --- |
| | | | | |

For each role, record the required capability, configured provider, effective
grants, actual calls, and reasons for exclusions. Exercise missing and changed
settings. Record the confirmed target and the outcome of cancel and retry.

## 3. Estimate priority

Copy the [default weights](../../config/benefit.json) or specify the project's
own named dimensions. Use positive integer weights totaling 100. Rate each
dimension from 1 to 5. A higher score is better, including greater control
over cost and risk. Explain each rating and record unknowns before ranking.

| Capability | Dimension | Weight | Rating | Basis and uncertainty |
| --- | --- | --- | --- | --- |
| | | | | |

Use `priority_score` to sum each weight times its rating and divide by five.
Vary uncertain ratings and weights. Record whether the ranking changes.
Keep this estimate separate from measured benefit.

## 4. Measure benefit

Use the same task, roles, devices, and sampling rules before and after the
change. Define the direction, unit, sample size, and threshold in advance.
For rates, retain both counts. Record unsuccessful attempts and total cost
when calculating cost per successful task. Leave undefined ratios unverified.

| Metric and unit | Target | Baseline | Candidate | Sample sizes | Change | Evidence |
| --- | --- | --- | --- | --- | --- | --- |
| | | | | | | |

Use `benefit_delta` with `direction="increase"` for completion rate or
`direction="decrease"` for task time. A positive result means improvement
in the metric's units. Compare it with the target. Include errors, retries,
source accuracy, accessibility, or cost when relevant. Any unauthorized
disclosure or operation fails the associated requirement regardless of score.

Score only against the success criteria above. A model reply without a product
outcome is not a benefit.

| Success criterion | Observed result | Benefit verdict (met / partial / unmet) | Residual risk |
| --- | --- | --- | --- |
| | | | |

## 5. Status Card

| Passed | Total | Percent | Remaining | Blocker | Next owner |
| --- | --- | --- | --- | --- | --- |
| | | | | | |

Do not mark complete while Remaining is non-empty.
