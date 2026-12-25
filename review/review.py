"""Prepare separate local review sheets or compare the returned ratings."""

import argparse
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from uuid import uuid4

DIMENSIONS = ("satisfaction", "edit_adequacy", "ordering", "compatibility", "verification")
REVIEWERS = ("A", "B")


def read(path: Path):
    def unique(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise ValueError(f"Duplicate JSON key in {path}")
        return obj

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def save(path: Path, data) -> None:
    with path.open("x", encoding="utf-8") as out:
        json.dump(data, out, ensure_ascii=False, indent=2)
        out.write("\n")


def prepare(root: Path, out: Path) -> None:
    fixtures = root / "fixtures"
    labels = read(fixtures / "plan_expectations.json")
    cases = read(fixtures / "evaluation_cases.json")["cases"] + labels["unsupported"]
    report = read(root / ".local/eval/plan_quality.json")
    rows = {r["id"]: r for r in report["cases"]}
    if (
        len(rows) != len(report["cases"])
        or len(rows) != 14
        or set(rows) != {c["id"] for c in cases}
    ):
        raise ValueError("Expected exactly the fourteen demo plans")
    tasks = {}
    key = {}
    for case in cases:
        name = case["id"]
        row = rows[name]
        plan = row["plan"]
        split = case.get("split", "unsupported")
        if (
            plan["issue"] != case["issue"]
            or row["split"] != split
            or row["provider_model_calls"]
            or plan["workspace_snapshot_id"] != report["snapshot_id"]
            or not plan["summary"].startswith("Fixture-generated ")
        ):
            raise ValueError(f"Unexpected demo input at {name}")
        reference = (
            {"gap": case["gap"]}
            if "gap" in case
            else {**labels["answerable"][name], "relevant_files": case["relevant_files"]}
        )
        tasks[name] = {
            "issue": case["issue"],
            "summary": plan["summary"].removeprefix("Fixture-generated "),
            **{k: plan[k] for k in ("facts", "changes", "risks", "verification", "unknowns")},
            "reference": reference,
        }
        key[name] = {"split": split}
    out.mkdir()
    for reviewer in REVIEWERS:
        order = list(tasks)
        random.SystemRandom().shuffle(order)
        packet, sheet = {}, {}
        for name in order:
            token = uuid4().hex[:12]
            key[name][reviewer] = token
            packet[token] = tasks[name]
            sheet[token] = {d: {"score": None, "reason": ""} for d in DIMENSIONS}
        save(out / f"{reviewer}-tasks.json", packet)
        save(out / f"{reviewer}-ratings.json", sheet)
    save(out / "coordinator.json", {"snapshot_id": report["snapshot_id"], "key": key})


def compare(out: Path) -> dict:
    index = read(out / "coordinator.json")
    key = index["key"]
    sheets = {r: read(out / f"{r}-ratings.json") for r in REVIEWERS}
    for reviewer, sheet in sheets.items():
        if (
            len(key) != 14
            or len(sheet) != len(key)
            or set(sheet) != {entry[reviewer] for entry in key.values()}
        ):
            raise ValueError(f"Missing, extra or mismatched tasks for reviewer {reviewer}")
        for token, ratings in sheet.items():
            if set(ratings) != set(DIMENSIONS):
                raise ValueError(f"Missing or unexpected dimension for {token}")
            for dimension, cell in ratings.items():
                score = cell["score"]
                reason = cell["reason"]
                if (
                    (score is not None and (type(score) is not int or score not in (0, 1, 2)))
                    or not isinstance(reason, str)
                    or not reason.strip()
                ):
                    raise ValueError(
                        f"Check {reviewer} {token} {dimension}: score and reason required, null allowed"
                    )
    counts = defaultdict(dict)
    differences = []
    for name, item in key.items():
        for dimension in DIMENSIONS:
            tally = counts[item["split"]].setdefault(
                dimension, Counter(cases=0, A_rated=0, B_rated=0, jointly_rated=0, disagreements=0)
            )
            a, b = (sheets[r][item[r]][dimension]["score"] for r in REVIEWERS)
            tally.update(cases=1, A_rated=int(a is not None), B_rated=int(b is not None))
            if a is not None and b is not None:
                tally["jointly_rated"] += 1
                if a != b:
                    tally["disagreements"] += 1
                    differences.append(
                        {"id": name, "dimension": dimension, "A": a, "B": b, "resolution": None}
                    )
    return {"snapshot_id": index["snapshot_id"], "counts": counts, "unresolved": differences}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Local packet directory")
    parser.add_argument(
        "--prepare-from", type=Path, metavar="REPO", help="Create packets from demo outputs"
    )
    args = parser.parse_args()
    if args.prepare_from:
        prepare(args.prepare_from, args.directory)
    else:
        print(json.dumps(compare(args.directory), indent=2))
