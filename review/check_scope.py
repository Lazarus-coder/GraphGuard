"""Check a local GraphGuard fixture report with Python 3.9+.

Run python3 -I -B -S check_scope.py <repository-root> after eval-plan-quality.
This reads saved plans and checks reported validation counts. It does not run
the planner, validate citations, rate plans or print fixture/report contents.
"""

import csv
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import mean

SPLITS = ("development", "heldout", "unsupported")
RATINGS = (
    "semantic_issue_satisfaction",
    "semantic_edit_adequacy",
    "semantic_ordering",
    "semantic_compatibility",
    "verification_adequacy",
)


def check(ok, section):
    if not ok:
        raise SystemExit(f"Mismatch in {section}")


def indexed(items):
    result = {row["id"]: row for row in items}
    check(len(result) == len(items), "unique case IDs")
    return result


def csv_cell(value):
    if value is None:
        return ""
    return json.dumps(value) if isinstance(value, list) else str(value)


def scope(plan, case, label):
    relevant = set(case.get("relevant_files", []))
    required = set(label["required_edits"]) if label is not None else set()
    optional = set(label.get("optional_edits", [])) if label is not None else set()
    check(not required & optional and required | optional <= relevant, "reference edits")
    check(bool(relevant) == (label is not None), "reference relevance")
    changes = plan["changes"]
    check(all(c["kind"] in ("modify_file", "create_file") for c in changes), "change kinds")

    def paths(items, kinds):
        return {f"{x['repository']}:{x['path']}" for x in items if x["kind"] in kinds}

    edits = paths(changes, {"modify_file"})
    new = paths(changes, {"create_file"})
    proposed = edits | new
    facts = paths(plan["facts"], {"file", "symbol"})
    unknown = any(x["description"].strip() for x in plan["unknowns"])
    if label is None:
        kind, nonempty, match = "unsupported", None, not changes and unknown
    elif required:
        kind, nonempty = "edit", bool(changes)
        match = not new and required <= edits <= required | optional
    else:
        kind, nonempty = "review", bool(facts)
        match = not changes and relevant <= facts
    hits = len(proposed & relevant)
    return {
        "kind": kind,
        "scope_matches": match,
        "has_unknown": unknown,
        "answerable_nonempty": nonempty,
        "gold_relevant_files": sorted(relevant),
        "planned_files": sorted(proposed),
        "missing_edits": sorted(required - edits),
        "extra_edits": sorted(new | (edits - (required | optional))),
        "file_precision": hits / max(len(proposed), 1) if relevant else None,
        "file_recall": hits / len(relevant) if relevant else None,
        "missing_verification": not any(x["command_id"].strip() for x in plan["verification"])
        if relevant
        else None,
        "missing_risk": not any(x["assessment"].strip() for x in plan["risks"])
        if relevant
        else None,
    }


def run(root):
    folder = root / ".local" / "eval"
    fixtures = root / "fixtures"
    refs = json.loads((fixtures / "plan_expectations.json").read_text(encoding="utf-8"))
    answerable = json.loads((fixtures / "evaluation_cases.json").read_text(encoding="utf-8"))[
        "cases"
    ]
    check(indexed(answerable).keys() == refs["answerable"].keys(), "answerable IDs")
    cases = indexed(answerable + refs["unsupported"])
    report = json.loads((folder / "plan_quality.json").read_text(encoding="utf-8"))
    rows = indexed(report["cases"])
    with (folder / "plan_quality.csv").open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        flat = indexed(list(reader))
        check(len(reader.fieldnames) == len(set(reader.fieldnames)), "CSV headers")
    check(rows.keys() == cases.keys() == flat.keys(), "report IDs")
    groups = {split: [] for split in SPLITS}
    totals = Counter()
    for key, case in cases.items():
        row = rows[key]
        check(flat[key] == {k: csv_cell(v) for k, v in row.items() if k != "plan"}, "CSV cells")
        plan = row["plan"]
        check(plan["workspace_snapshot_id"] == report["snapshot_id"], "snapshot")
        check(
            plan["issue"] == case["issue"] and row["split"] == case.get("split", "unsupported"),
            "case alignment",
        )
        expected = scope(plan, case, refs["answerable"].get(key))
        check(
            all(type(row[k]) is type(v) and row[k] == v for k, v in expected.items()),
            "scope fields",
        )
        check(all(row[k] is None for k in RATINGS), "unrated fields")
        groups[row["split"]].append(row)
        kind = expected["kind"]
        totals[kind] += 1
        totals[kind + "_extra"] += len(expected["extra_edits"])
        totals["missing"] += len(expected["missing_edits"])
        totals["unknown"] += expected["has_unknown"]
        totals["calls"] += row["provider_model_calls"]
        totals["claims"] += row["unsupported_claims"]

    check(report["aggregates"].keys() == groups.keys(), "split coverage")
    lines = []
    for split, group in groups.items():

        def count(key, group=group):
            return sum(r[key] for r in group)

        agg = {
            "cases": len(group),
            "structurally_valid": count("structural_valid"),
            "scope_matches": count("scope_matches"),
            "semantic_quality_rated": 0,
        }
        if split != "unsupported":
            agg.update(
                mean_file_precision=mean(r["file_precision"] for r in group),
                mean_file_recall=mean(r["file_recall"] for r in group),
                nonempty_plans=count("answerable_nonempty"),
                missing_verification=count("missing_verification"),
                missing_risk=count("missing_risk"),
            )
        check(agg == report["aggregates"][split], "aggregates")
        lines.append(
            f"{split} cases={len(group)} valid={agg['structurally_valid']} scope={agg['scope_matches']}"
        )
    print(
        f"csv_json_rows={len(rows)} checked_cells={len(rows) * len(reader.fieldnames)} aggregates={len(groups)}"
    )
    print(*lines, sep="\n")
    print(
        " ".join(
            f"{k}={totals[k]}"
            for k in (
                "edit",
                "review",
                "unsupported",
                "edit_extra",
                "review_extra",
                "unsupported_extra",
                "missing",
                "unknown",
                "calls",
                "claims",
            )
        )
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python3 check_scope.py <repository-root>")
    try:
        run(Path(sys.argv[1]))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error):
        raise SystemExit("Missing or malformed fixture or report") from None
