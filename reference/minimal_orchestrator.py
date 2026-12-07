#!/usr/bin/env python3
"""Minimal reference implementation of the orchestration mechanisms
described in this repository's case report.

It demonstrates, in one small pure-stdlib program, the four mechanisms that
the production system relies on:

  1. every dispatch is minted a unique dispatch_id plus a generation number;
  2. every write-back is verified against the ledger's *current* id and
     generation before it may touch state — stale write-backs are rejected;
  3. a write-back with no completion marker is never treated as completed,
     no matter what its prose claims;
  4. acceptance is three-state: verified-ok / problem-found / cannot-verify,
     and only "verified-ok" requires an actual artifact plus marker.

Run the demo:

    python3 reference/minimal_orchestrator.py

It prints three traces: a normal completion, a stale write-back being
rejected, and a fake completion being judged not completed.
"""
from dataclasses import dataclass, field


@dataclass
class Dispatch:
    dispatch_id: str
    generation: int
    task: str


@dataclass
class Ledger:
    """The single source of truth for dispatch state."""
    _seq: int = 0
    current: dict = field(default_factory=dict)   # task_key -> Dispatch
    state: dict = field(default_factory=dict)     # task_key -> accepted result

    def dispatch(self, task_key, task):
        self._seq += 1
        prev = self.current.get(task_key)
        generation = 1 if prev is None else prev.generation + 1
        d = Dispatch(f"D-{self._seq:03d}", generation, task)
        self.current[task_key] = d
        return d


@dataclass
class WriteBack:
    dispatch_id: str
    generation: int
    claim: str                 # free-text self-report from the executor
    done_marker: bool = False  # a completion marker was actually written
    artifact: str = None       # a verifiable artifact reference, if any


def verify_writeback(ledger, task_key, wb):
    """Verify id + generation against the ledger before accepting anything.

    Returns (accepted: bool, reason: str)."""
    current = ledger.current.get(task_key)
    if current is None:
        return False, "no active dispatch for this task"
    if wb.dispatch_id != current.dispatch_id:
        return False, (f"stale dispatch_id {wb.dispatch_id} "
                       f"(current is {current.dispatch_id})")
    if wb.generation != current.generation:
        return False, (f"stale generation {wb.generation} "
                       f"(current is {current.generation})")
    return True, "id and generation match the ledger"


def accept(ledger, task_key, wb):
    """Three-state acceptance. Returns one of:
    'VERIFIED_OK' / 'PROBLEM_FOUND' / 'CANNOT_VERIFY' plus a note."""
    ok, reason = verify_writeback(ledger, task_key, wb)
    if not ok:
        return "PROBLEM_FOUND", f"write-back rejected: {reason}"
    if wb.done_marker and wb.artifact:
        ledger.state[task_key] = wb.artifact
        return "VERIFIED_OK", f"marker present, artifact recorded: {wb.artifact}"
    if wb.done_marker or wb.artifact:
        return "CANNOT_VERIFY", "marker and artifact must both be present; one is missing"
    # Prose claim only: no marker, no artifact -> never completed.
    return "PROBLEM_FOUND", "claim without completion marker or artifact: judged NOT completed"


def trace(title, lines):
    print(f"--- {title} ---")
    for line in lines:
        print(line)
    print()


def demo():
    ledger = Ledger()

    # Scenario 1: normal completion.
    d = ledger.dispatch("research", "collect sources and write notes")
    wb = WriteBack(d.dispatch_id, d.generation,
                   claim="done, notes written",
                   done_marker=True, artifact="notes.md (38 lines, read back)")
    verdict, note = accept(ledger, "research", wb)
    trace("scenario 1: normal completion", [
        f"dispatch: {d.dispatch_id} generation={d.generation}",
        f"write-back claim: {wb.claim!r}",
        f"acceptance: {verdict} — {note}",
    ])

    # Scenario 2: a late write-back from the previous dispatch is rejected.
    d1 = ledger.dispatch("report", "generate the weekly report")
    d2 = ledger.dispatch("report", "generate the weekly report (re-dispatch)")
    stale = WriteBack(d1.dispatch_id, d1.generation,
                      claim="report done", done_marker=True, artifact="report.md")
    verdict, note = accept(ledger, "report", stale)
    trace("scenario 2: stale write-back rejected", [
        f"dispatch #1: {d1.dispatch_id} generation={d1.generation}",
        f"dispatch #2: {d2.dispatch_id} generation={d2.generation}",
        f"late write-back arrives carrying {stale.dispatch_id} generation={stale.generation}",
        f"acceptance: {verdict} — {note}",
        f"ledger state for 'report': {ledger.state.get('report')!r} (untouched by the stale write-back)",
    ])

    # Scenario 3: fake completion — confident prose, no marker, no artifact.
    d = ledger.dispatch("migration", "migrate files and verify")
    fake = WriteBack(d.dispatch_id, d.generation,
                     claim="migration completed successfully, everything is fine")
    verdict, note = accept(ledger, "migration", fake)
    trace("scenario 3: fake completion judged not completed", [
        f"dispatch: {d.dispatch_id} generation={d.generation}",
        f"write-back claim: {fake.claim!r}",
        f"done_marker: {fake.done_marker}, artifact: {fake.artifact!r}",
        f"acceptance: {verdict} — {note}",
    ])


if __name__ == "__main__":
    demo()
