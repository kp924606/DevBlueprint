# Upgrade a derived project

Use this procedure for a project created by [bootstrap](ADOPTION.md). For
another repository, use the [adoption Skill](../../.agents/skills/template-adoption/SKILL.md)
to resolve ownership and collisions first.

## Compare two releases

1. Preserve the current product revision and its original `release/base-lock.json`.
   Check this file against the previous trusted release. A local digest list
   cannot establish its own origin.
2. Verify the new archive against the published checksum. Extract it outside
   the product. Keep both directories stable during the comparison.
3. From that trusted release, run the read-only planner.

```sh
python -B tools/release.py verify
python -B tools/upgrade.py --product ../my-product
```

New products default to `shared`. For an existing installation that needs
active Cursor mirrors, use `--skill-layout mirrored` during the comparison.
The plan lists installed paths. A mirrored product receives the contents of
each incoming `.cursor/skills/<name>/SKILL.md.in` at `SKILL.md`. Verify
both copies against the incoming lock before adopting them.

An older release may have shipped two different active bodies for a name.
Verify the original base lock against that release and compare each path
against its own recorded digest. Review the differences before merging.
A local edit that competes with the incoming change is a conflict. A new
installation or incoming release with divergent mirrors is rejected.

The base lock records upstream content, not the selected installation mode.
Compare like with like. A missing mirror might be an intentional deletion.
When switching to mirrored mode, have the owner compare a fresh mirrored
installation with local files and approve the additional copies explicitly.

To migrate a dual reader to `shared`, review each active mirror reported as
a conflict. Compare local changes with the previous base and preserve
customizations in the canonical Skill. Retire only reviewed copies. Check
each host from both the root and a subdirectory before accepting the change.
The planner never removes files.

The planner compares the old base, product bytes and incoming release at
each path in either release. Product files outside that union stay private
and untouched. It returns 0 for a plan without conflicts, 1 for conflicts
and 2 for invalid inputs. No exit code grants permission to apply changes.

| Group | Decision |
| --- | --- |
| `unchanged` | The product already matches the incoming file or both lack it. |
| `add` | The path is new and vacant. Check its dependencies before adoption. |
| `local_only` | Keep the product customization or intentional deletion. |
| `review` | The base changed. Review compatibility with product callers. |
| `remove` | The upstream file disappeared. Check consumers before retiring it. |
| `conflict` | Resolve competing edits, additions or deletions with the owner. |

## Test the upgrade

Work on an isolated branch. Recheck the comparison if any input changes.
Merge the selected changes and their consumers. Keep the product profile,
requirements, traceability and local rules. Migrate direct resource checks to
[explicit inventory](RESOURCE-LIFECYCLE.md) before accepting cleanup.

Rehearse an existing user journey with old data and repeat the upgrade.
Check that neither saved work nor access changes unexpectedly. Run the
product tests and record any unresolved exclusions. After accepting a full
upgrade, preserve the new release lock as the product's next base lock.
For partial adoption keep the old base and document the exceptions.
Roll back the reviewed changes and base lock together if verification fails.

## Verify a product package

For a derived product that ships bundles, give the [receiver](AGENT-HANDOFF.md)
an independent inventory from approved sources. Count every layer, including
files hidden by later layers. A build directory may contain drafts, caches or
shared data. Allow only reviewed inputs. Compare like platforms and formats
against an accepted baseline and set the permitted growth in bytes in advance.

Inside the receiver's `measure` callback, inspect the exact candidate bytes.
Use a trusted reader with size limits. Reject unsupported member types and
preserve duplicate names. For every regular file record a
`PackageMember(role, layer, path, size, digest)` with relative path, file byte
count and SHA-256. Supply a tuple for each inventory. For a single archive,
use one layer. Read the immutable build ID from the isolated load itself.

```python
from tools.artifact_delivery import package_issues

def inspect_bundle(data, plan, members, loaded_id):
    return package_issues(
        plan.approved_members, members, content=data,
        baseline_bytes=plan.previous_size, max_growth_bytes=plan.growth_limit,
        approved_build=plan.build_id, loaded_build=loaded_id,
    )
```

Only an empty issue list supports the corresponding observation. Missing
measurements or invalid entries leave it unverified. The helper compares
records and the total packaged byte count. It never opens or runs a bundle.

Verify a fresh offline install, upgrade existing records twice, restart and
exercise the affected operations locally. Check backup restoration before
switching versions. Preserve writes made during the switch and reconcile
uncertain effects before retry. Keep reported symptoms, possible causes and
local results distinct. An unavailable customer environment stays unknown.
