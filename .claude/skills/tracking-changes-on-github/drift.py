"""Compare OpenSpec changes with their change issues on the roadmap board.

Read-only: runs `openspec list`, lists openspec/changes/archive, and reads
project 8 and issue states with gh. Prints one line per mismatch and exits 1
if there is any, 0 if the board agrees with the repo.

Usage (from the repo root): mise exec -- python3 .claude/skills/tracking-changes-on-github/drift.py
"""

import json
import re
import subprocess
import sys
from pathlib import Path

CHECKLIST = "## Before this closes"
OWNER, PROJECT, REPO = "othiym23", "8", "othiym23/manga-db"


TRIP_MILESTONE = "Japan trip"

# Status follows Stage, so the board's index shows what is moving without
# asking (owner, 2026-12-20; docs/workflow.md § Tracking on GitHub).
STATUS_FOR_STAGE = {
    "proposed": "Todo",
    "designed": "In Progress",
    "planned": "In Progress",
    "implementing": "In Progress",
    "verifying": "In Progress",
    "deploying": "In Progress",
}


def run(*cmd: str) -> str:
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def main() -> int:
    active = {
        c["name"]: c for c in json.loads(run("openspec", "list", "--json"))["changes"]
    }
    archive = Path("openspec/changes/archive")
    # Archive folders are YYYY-MM-DD-<change id>; sorted so output is stable.
    archived = {
        re.sub(r"^\d{4}-\d{2}-\d{2}-", "", p.name)
        for p in sorted(archive.iterdir())
        if p.is_dir()
    }
    items = json.loads(
        run(
            "gh",
            "project",
            "item-list",
            PROJECT,
            "--owner",
            OWNER,
            "--limit",
            "1000",
            "--format",
            "json",
        )
    )["items"]
    on_board = {i["change"]: i for i in items if i.get("change")}

    problems: list[str] = []
    notes: list[str] = []
    for name in sorted(active):
        if name not in on_board:
            problems.append(
                f"{name}: active change with no change issue on the board (Change field)"
            )
    for name, item in sorted(on_board.items()):
        number = item["content"]["number"]
        issue = json.loads(
            run("gh", "issue", "view", str(number), "-R", REPO, "--json", "state,body")
        )
        state, body = issue["state"], issue["body"]
        stage, status = item.get("stage"), item.get("status")
        where = f"{name} (#{number})"
        if name in archived:
            if state != "CLOSED":
                problems.append(f"{where}: change is archived but the issue is {state}")
            if stage != "archived":
                problems.append(f"{where}: change is archived but Stage is {stage}")
            if status != "Done":
                problems.append(f"{where}: change is archived but Status is {status}")
            continue
        # Not archived: the issue must be open and the Stage short of archived.
        if CHECKLIST not in body:
            problems.append(f'{where}: the issue body has no "{CHECKLIST}" checklist')
        if state == "CLOSED":
            problems.append(
                f"{where}: issue is CLOSED but the change is not archived; reopen it"
            )
        if stage == "archived":
            problems.append(
                f"{where}: Stage is archived but the change is not in openspec/changes/archive"
            )
        want = STATUS_FOR_STAGE.get(stage)
        if want and status != want:
            problems.append(
                f"{where}: Stage is {stage} but Status is {status}; set {want}"
            )
        if name not in active:
            # Expected until the change's first PR merges, so it is a note.
            notes.append(f"note: {where}: no openspec/changes/{name} on this checkout")
        elif (
            stage in ("proposed", "designed", "planned")
            and active[name]["completedTasks"]
        ):
            done, total = active[name]["completedTasks"], active[name]["totalTasks"]
            problems.append(f"{where}: Stage is {stage} but tasks.md is {done}/{total}")

    # Phase pre-trip and the trip milestone go together (docs/workflow.md),
    # for every open issue, not only change issues.
    issues = json.loads(
        run(
            "gh",
            "issue",
            "list",
            "-R",
            REPO,
            "--state",
            "open",
            "--limit",
            "1000",
            "--json",
            "number,milestone",
        )
    )
    phases = {item["content"].get("number"): item.get("phase") for item in items}
    for issue in issues:
        number = issue["number"]
        on_trip = (issue.get("milestone") or {}).get("title") == TRIP_MILESTONE
        pre_trip = phases.get(number) == "pre-trip"
        if pre_trip and not on_trip:
            problems.append(
                f"#{number}: Phase is pre-trip but not on the {TRIP_MILESTONE} milestone"
            )
        elif on_trip and not pre_trip:
            problems.append(
                f"#{number}: on the {TRIP_MILESTONE} milestone but Phase is {phases.get(number)}"
            )

    for line in problems + notes:
        print(line)
    if not problems:
        print(f"ok: {len(on_board)} change issues agree with the repo")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
