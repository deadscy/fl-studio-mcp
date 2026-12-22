"""Bounded Piano Roll runtime, embedded verbatim into a generated .pyscript.

File mode uses one pre-created result file in the script's directory (verified on host).
No network, MIDI modules, eval, worker threads, or preview callbacks in FL.
The current score and stopped/Record-off status require a visual confirmation.
"""

import json
import math
import time

FIELDS = (
    "number",
    "time",
    "length",
    "group",
    "pan",
    "velocity",
    "release",
    "color",
    "fcut",
    "fres",
    "pitchofs",
    "slide",
    "porta",
    "muted",
    "selected",
    "repeats",
)
MAX_NOTES = 8  # UI result must remain small enough to inspect/transcribe in this pilot.
FILE_MAX_NOTES = 512
FLOATS = (4, 5, 6, 8, 9)
BOOLS = (11, 12, 13, 14)


def normalized(value, index):
    # Independent host reads: velocity .8 -> 102/128; pan .37 -> 47/128.
    if index in (4, 5):
        return round(round(value * 128) / 128, 6)
    # API 45 host commits these two controls to 8 bits after the script returns.
    # Compare their committed representation, including the .5 -> 128/255 midpoint.
    if index in (8, 9):
        return round(round(value * 255) / 255, 6)
    return round(value, 6)


def canonical(rows):
    return sorted(rows, key=lambda row: tuple(row))


def note_row(note):
    row = [getattr(note, field) for field in FIELDS]
    for j in FLOATS:
        if not math.isfinite(row[j]):
            raise ValueError("invalid_state: non-finite note property")
        row[j] = normalized(row[j], j)
    for j in BOOLS:
        row[j] = bool(row[j])
    return row


def snapshot(flp, maximum=MAX_NOTES):
    score = flp.score
    if score.noteCount > maximum:
        raise ValueError("score_too_large: limit " + str(maximum) + "; nothing changed")
    rows = []
    for i in range(score.noteCount):
        note = score.getNote(i)
        rows.append(note_row(note))
    return {"ppq": score.PPQ, "sig": [score.tsnum, score.tsden], "notes": canonical(rows)}


def rows_match(left, right):
    return all(
        abs(a - b) <= 0.00002 if i in FLOATS else a == b
        for i, (a, b) in enumerate(zip(left, right))
    ) and len(left) == len(right)


def subtract(rows, required, exact=False):
    """Multiset subtraction, retaining actual indexes even for duplicate notes."""
    remaining = list(enumerate(rows))
    for wanted in required:
        for pos, (_, actual) in enumerate(remaining):
            if (actual == wanted) if exact else rows_match(actual, wanted):
                remaining.pop(pos)
                break
        else:
            raise ValueError("verification_failed: original note changed or missing")
    return remaining


def verify_append(before, after, added):
    if before["ppq"] != after["ppq"] or before["sig"] != after["sig"]:
        raise ValueError("verification_failed: score timing changed")
    extras = subtract(after["notes"], before["notes"])
    if len(extras) != len(added) or subtract([row for _, row in extras], added):
        raise ValueError("verification_failed: appended notes differ")


def locate(rows, wanted):
    remaining = list(enumerate(rows))
    found = []
    for required in wanted:
        for pos, (index, row) in enumerate(remaining):
            if row == required:
                found.append(index)
                remaining.pop(pos)
                break
        else:
            raise ValueError("conflict: target note not found")
    return found


def construct_notes(flp, rows):
    notes = []
    for row in rows:
        note = flp.Note()
        for field, value in zip(FIELDS, row):
            setattr(note, field, value)
        notes.append(note)
    return notes


def apply_plan(flp, plan, additions):
    # Deletes are descending, then rebind sets against the remaining native notes.
    rows = [note_row(flp.score.getNote(i)) for i in range(flp.score.noteCount)]
    for index in sorted(locate(rows, plan["deletes"]), reverse=True):
        flp.score.deleteNote(index)
    rows = [note_row(flp.score.getNote(i)) for i in range(flp.score.noteCount)]
    indexes = locate(rows, [change["before"] for change in plan["sets"]])
    targets = [flp.score.getNote(i) for i in indexes]
    for note, change in zip(targets, plan["sets"]):
        for i, (old, new) in enumerate(zip(change["before"], change["after"])):
            if old != new:
                setattr(note, FIELDS[i], new)
    for note in additions:
        flp.score.addNote(note)


def execute(flp, job, now=None):
    """Return a result only after reading actual score. No automatic rollback/retry."""
    now = time.time if now is None else now
    result = {"id": job["id"], "status": "error"}
    mutated = False

    def take():
        return snapshot(flp, job.get("max_notes", MAX_NOTES))

    try:
        if now() > job["expires_at"]:
            raise ValueError("expired: prepare a fresh script")
        before = take()
        if job["action"] != "read" and before != job["before"]:
            raise ValueError("conflict: score differs from accepted snapshot; nothing changed")
        if job["action"] == "read":
            result.update(status="read", score=before)
            return result

        form = flp.ScriptDialog(
            "FL MCP C2: " + job["action"],
            "Target: " + job["target_label"] + "\n"
            "Check project, pattern and Piano Roll channel visually. "
            "This API cannot identify them or inspect transport. "
            "Confirm only while stopped, Record off. Cancel leaves notes unchanged.",
        )
        form.restoreFormValues = False
        form.addInputCheckbox("Confirm checks", False)
        if not form.execute() or not form.getInputValue("Confirm checks"):
            result.update(status="cancelled")
            return result
        # The modal may have been left open while another controller changed the score.
        if now() > job["expires_at"] or take() != before:
            raise ValueError("conflict: expired or score changed during confirmation")
        if "plan" in job:
            additions = construct_notes(flp, job["plan"]["adds"])
            mutated = any(job["plan"].values())
            apply_plan(flp, job["plan"], additions)
            after = take()
            if after != job["desired"]:
                raise ValueError("verification_failed: planned score differs from read-back")
        elif job["action"] == "append":
            for row in job["added"]:
                note = flp.Note()
                for field, value in zip(FIELDS, row):
                    setattr(note, field, value)
                mutated = True  # A setter failure can leave a partial outcome.
                flp.score.addNote(note)
            after = take()
            verify_append(before, after, job["added"])
        elif job["action"] == "restore":
            # Find extras in native order, then delete backwards. Never clear/rebuild old notes.
            native_rows = []
            for i in range(flp.score.noteCount):
                note = flp.score.getNote(i)
                native_rows.append(
                    [
                        normalized(getattr(note, f), j) if j in FLOATS else getattr(note, f)
                        for j, f in enumerate(FIELDS)
                    ]
                )
            extras = subtract(native_rows, job["restore"]["notes"], exact=True)
            for index, _ in sorted(extras, reverse=True):
                mutated = True
                flp.score.deleteNote(index)
            after = take()
            if after != job["restore"]:
                raise ValueError("verification_failed: restore read-back differs")
        else:
            raise ValueError("unsupported action")
        result.update(status="applied", score=after)
    except Exception as exc:
        result.update(error=str(exc), outcome_unknown=mutated)
    return result


def run(flp, job):
    output = job.get("result_file")
    if output:
        # Existing file inside this script's directory; verified on the Windows host.
        # A persistent claim fails closed after crash/undo and prevents repeat writes.
        try:
            with open(output, "r", encoding="utf-8") as source:
                previous = json.load(source)
            if previous.get("id") != job["id"] or previous.get("status") != "pending":
                flp.Utils.log("FL MCP C: stale or already claimed job; skipped")
                return
            with open(output, "w", encoding="utf-8") as target:
                json.dump({"id": job["id"], "status": "executing"}, target)
        except Exception:
            flp.Utils.ShowMessage("FL MCP C: result channel unavailable; no notes changed.")
            return
    result = execute(flp, job)
    text = json.dumps(result, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
    if output:
        try:
            with open(output, "w", encoding="utf-8") as target:
                target.write(text)
            flp.Utils.log("FL MCP C: result ready " + job["id"])
        except Exception:
            flp.Utils.ShowMessage(
                "FL MCP C: result write failed; outcome unknown. "
                "Read score before retrying. ID " + job["id"]
            )
    else:
        flp.Utils.ShowMessage(text)
