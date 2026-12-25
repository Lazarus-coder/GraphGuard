# Checking scope and preparing independent reviews

These optional scripts support [GraphGuard #13](https://github.com/ninadnaik03/GraphGuard/pull/13) on the [14 synthetic plans](../docs/EVALUATION.md#plan-scope-and-blinded-review). They are outside the PR. No human ratings have been collected.

## Verify the automatic report

Use the demo checkout with the PR at [47e46a2](https://github.com/Lazarus-coder/GraphGuard/commit/47e46a26b1378dfe8096bdbbe6d22fe76c2be5f3). Run the project's demo setup and `eval-plan-quality` once on the nine-file corpus. With the `.local/eval/plan_quality.json` and `.csv` files in place, the scripts need only Python 3.12. Set `repo` to the demo checkout and run the following from this fork's root.

```sh
repo=/path/to/demo-checkout
python -IBS review/check_scope.py "$repo"
python -BS review/test_review.py "$repo"
```

The [local observation](observed.txt) covers all 308 CSV cells, 14 original JSON plans, reference alignment, common snapshot and three split summaries. The checker recomputes file scope from the saved changes and facts. It reads the recorded citation-validation results without rerunning the validator.

Eight edit requests included all required paths but accumulated 32 extra paths across cases. Four review requests accumulated 27 edits and two unsupported requests accumulated 12. Repeated paths in different issues count separately. One plan met the reference scope, all 14 passed structural validation, and all 70 human judgments remained null. Scope alone cannot establish that the changes would work.

## Coordinator workflow

Use only the local synthetic demo. Reviewers need the same nine committed source files and the relevant cited evidence from that snapshot. The packet retains evidence references, which cannot on their own recover the original evidence spans. Have the coordinator supply those sources and explain unresolved identifiers without showing scores. Inspect the files locally before sharing. Keep packets, ratings, the coordinator key and any adjudication outside version control.

```sh
d=$(mktemp -d)
python -IBS review/review.py "$d/packets" --prepare-from "$repo"
```

The command creates separate randomized orders and case tokens for A and B. Each reviewer uses only their own tasks and ratings JSON, the source materials and the rubric below. The tasks show the issue, proposed plan and reference expectations. They omit the provider prefix, split, original case key, snapshot identifiers and automatic scores. The task wording and repeated template may reveal the type of case or planner. Blinding is limited.

For each dimension, enter integer 0 (wrong or absent), 1 (partial) or 2 (adequate), plus a short source-based reason. Use JSON `null` with a reason for missing or inapplicable judgments. Allow justified alternatives to the reference.

| Key | What to check |
| --- | --- |
| satisfaction | Does the response solve the request, answer the review question, or name the real evidence gap without guessing? |
| edit_adequacy | Are changes actionable, necessary and limited to the relevant boundaries? |
| ordering | Are prerequisites and rollout steps in a workable order? |
| compatibility | Does the response address concrete risks and unresolved assumptions? |
| verification | Are the proposed checks and expected outcomes capable of detecting failure? |

After the reviewers have returned independent sheets, retain each original and put a copy of each completed ratings file under its original filename in the local packet directory. Keep the coordinator file private. To compare the ratings, run the following.

```sh
python -IBS review/review.py "$d/packets" > "$d/comparison.json"
```

Report each split and dimension with its number of cases, each reviewer's rated count, jointly rated denominator and disagreements. A zero denominator means agreement is unavailable. Missing ratings stay out of the comparisons. Keep any resolution and rationale in a separate copy of the disagreement list. No adjudication or score is inferred. The tests use synthetic entries only, including a deliberate disagreement, a null, invalid scores and missing or duplicate keys.

Prepared with Codex.
