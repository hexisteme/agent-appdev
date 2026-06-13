"""build_ledger.sqlite — development-utility tracking (BUILD_PROMPT §5).

Records each build, which gates passed, and the post-hoc regret of architecture
decisions. The hub reports utility back (report_outcome) and `stats` surfaces
which gate most often blocks and which ADR was later regretted.

TODO (deferred — roadmap Tier 2, not yet coded): *strengthen the next build's
checklist* from those stats. The ROLES in subagents.py are static constants today;
nothing reads gate_stats/adr_outcomes to adjust them. Deferred until enough real-
build outcome samples exist (4-party debate 2026-05-29: a learning loop with no
data is an empty vessel) — do not claim the loop is closed until that wiring lands.
Backed by stdlib sqlite3 — no deps.
"""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from agent_appdev.config import LEDGER_DB
from agent_appdev.domain import ADR, Gate, GateResult


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class BuildLedger:
    """Append + aggregate store for build outcomes and ADR regret."""

    def __init__(self, db_path: Path | str = LEDGER_DB) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._cx = sqlite3.connect(self.db_path)
        self._cx.row_factory = sqlite3.Row
        self._create_schema()

    def _create_schema(self) -> None:
        self._cx.executescript(
            """
            CREATE TABLE IF NOT EXISTS builds (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                product TEXT NOT NULL,
                stack TEXT NOT NULL,            -- json list
                gates_passed TEXT NOT NULL,     -- json list of gate names
                ship_passed INTEGER NOT NULL,   -- 0/1
                output_ref TEXT,
                task_id TEXT,                   -- bus task_id (for hub outcome matching)
                outcome_score REAL              -- hub-reported utility, NULL until reported
            );
            CREATE TABLE IF NOT EXISTS gate_stats (
                gate TEXT PRIMARY KEY,
                n INTEGER NOT NULL DEFAULT 0,
                n_passed INTEGER NOT NULL DEFAULT 0,
                total_retries INTEGER NOT NULL DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS adr_outcomes (
                adr_id INTEGER PRIMARY KEY AUTOINCREMENT,
                ts TEXT NOT NULL,
                decision TEXT NOT NULL,
                rationale TEXT NOT NULL,
                council_ref TEXT,
                regretted INTEGER,              -- NULL until outcome known
                note TEXT,
                falsifier TEXT DEFAULT '',      -- B2: how this decision is proven wrong
                review_date TEXT DEFAULT ''      -- B2: ISO date to re-check the decision
            );
            """
        )
        self._migrate()
        self._cx.commit()

    def _migrate(self) -> None:
        """Add columns missing from an older table (idempotent)."""
        cols = {row["name"] for row in self._cx.execute("PRAGMA table_info(builds)")}
        if "task_id" not in cols:
            self._cx.execute("ALTER TABLE builds ADD COLUMN task_id TEXT")
        if "outcome_score" not in cols:
            self._cx.execute("ALTER TABLE builds ADD COLUMN outcome_score REAL")
        acols = {row["name"] for row in self._cx.execute("PRAGMA table_info(adr_outcomes)")}
        if "falsifier" not in acols:
            self._cx.execute("ALTER TABLE adr_outcomes ADD COLUMN falsifier TEXT DEFAULT ''")
        if "review_date" not in acols:
            self._cx.execute("ALTER TABLE adr_outcomes ADD COLUMN review_date TEXT DEFAULT ''")

    # --- writes ---------------------------------------------------------------

    def record_build(
        self,
        product: str,
        stack: list[str],
        results: list[GateResult],
        output_ref: str | None = None,
        task_id: str | None = None,
    ) -> int:
        gates_passed = [r.gate.name for r in results if r.passed]
        ship_passed = any(r.gate is Gate.SHIP and r.passed for r in results)
        cur = self._cx.execute(
            "INSERT INTO builds (ts, product, stack, gates_passed, ship_passed, output_ref, task_id)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (_now(), product, json.dumps(stack), json.dumps(gates_passed),
             int(ship_passed), output_ref, task_id),
        )
        self._cx.commit()
        return int(cur.lastrowid)

    def absorb_outcome_log(self, lines: list[dict]) -> int:
        """Fold the hub's utility feedback into the ledger (#5 worker half).

        The hub appends `{"event":"outcome_reported","task_id":...,"outcome_score":...}`
        to log/<date>.jsonl. The worker reads those lines and stamps the matching
        build's outcome_score, closing the loop (BUILD_PROMPT §5: 허브 사후 효용 회신
        → 학습). Returns the number of builds updated. The hub *sending* the feedback
        is hub-side (HUB_TASKS); this is the worker absorbing what arrives."""
        updated = 0
        for line in lines:
            if line.get("event") != "outcome_reported":
                continue
            tid, score = line.get("task_id"), line.get("outcome_score")
            if tid is None or score is None:
                continue
            cur = self._cx.execute(
                "UPDATE builds SET outcome_score = ? WHERE task_id = ?", (score, tid)
            )
            updated += cur.rowcount
        self._cx.commit()
        return updated

    def record_build_outcome(self, build_id: int, score: float) -> bool:
        """Solo-builder loop close (#5): stamp a build's utility *without a hub*.

        The hub path (absorb_outcome_log) matches by task_id and only fires when a
        hub actually reports. A solo builder has no hub, so the ledger stayed write-
        only (reported=0 over 15 builds). This lets the builder act as their own hub:
        `agent-appdev outcome --build <id> --score <0..1>`. Returns False if no build
        has that id (so the CLI can fail loudly instead of silently no-op)."""
        cur = self._cx.execute(
            "UPDATE builds SET outcome_score = ? WHERE id = ?", (score, build_id)
        )
        self._cx.commit()
        return cur.rowcount > 0

    def recent_builds(self, limit: int = 10) -> list[dict]:
        """Most-recent builds with their id + outcome_score — the listing the
        `outcome` prompt shows so the builder knows which ids are still unreported."""
        rows = self._cx.execute(
            "SELECT id, ts, product, ship_passed, outcome_score, task_id FROM builds "
            "ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            {"id": r["id"], "ts": r["ts"], "product": r["product"],
             "ship_passed": bool(r["ship_passed"]),
             "outcome_score": r["outcome_score"], "task_id": r["task_id"]}
            for r in rows
        ]

    def open_adrs(self, limit: int = 20) -> list[dict]:
        """ADRs whose regret is still unknown (regretted IS NULL) — the full set the
        builder can close, broader than adrs_due_for_review (which gates on review_date
        for attention-scan). Most recent first."""
        rows = self._cx.execute(
            "SELECT adr_id, ts, decision, review_date, falsifier FROM adr_outcomes "
            "WHERE regretted IS NULL ORDER BY adr_id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [
            {"adr_id": r["adr_id"], "ts": r["ts"], "decision": r["decision"],
             "review_date": r["review_date"], "falsifier": r["falsifier"]}
            for r in rows
        ]

    def outcome_summary(self) -> dict:
        """Aggregate hub-reported outcomes: mean score over builds that have one."""
        rows = self._cx.execute(
            "SELECT outcome_score FROM builds WHERE outcome_score IS NOT NULL"
        ).fetchall()
        n = len(rows)
        mean = round(sum(r["outcome_score"] for r in rows) / n, 3) if n else None
        return {"reported": n, "mean_outcome_score": mean}

    def update_gate_stats(self, results: list[GateResult], retries: dict[str, int] | None = None) -> None:
        """Fold one build's gate outcomes into the running pass-rate stats."""
        retries = retries or {}
        for r in results:
            name = r.gate.name
            self._cx.execute(
                "INSERT INTO gate_stats (gate, n, n_passed, total_retries) VALUES (?, 0, 0, 0)"
                " ON CONFLICT(gate) DO NOTHING",
                (name,),
            )
            self._cx.execute(
                "UPDATE gate_stats SET n = n + 1, n_passed = n_passed + ?, "
                "total_retries = total_retries + ? WHERE gate = ?",
                (int(r.passed), int(retries.get(name, 0)), name),
            )
        self._cx.commit()

    def record_adr(self, adr: ADR) -> int:
        cur = self._cx.execute(
            "INSERT INTO adr_outcomes (ts, decision, rationale, council_ref, regretted, note,"
            " falsifier, review_date) VALUES (?, ?, ?, ?, NULL, '', ?, ?)",
            (_now(), adr.decision, adr.rationale, adr.council_ref, adr.falsifier, adr.review_date),
        )
        self._cx.commit()
        return int(cur.lastrowid)

    def report_adr_outcome(self, adr_id: int, regretted: bool, note: str = "") -> None:
        """Close the loop: the hub reports whether an architecture decision was
        later regretted, feeding the regret rate."""
        self._cx.execute(
            "UPDATE adr_outcomes SET regretted = ?, note = ? WHERE adr_id = ?",
            (int(regretted), note, adr_id),
        )
        self._cx.commit()

    # --- reads ----------------------------------------------------------------

    def gate_stats(self) -> list[dict]:
        rows = self._cx.execute(
            "SELECT gate, n, n_passed, total_retries FROM gate_stats ORDER BY gate"
        ).fetchall()
        out = []
        for row in rows:
            n = row["n"] or 0
            out.append({
                "gate": row["gate"],
                "n": n,
                "pass_rate": round(row["n_passed"] / n, 3) if n else None,
                "mean_retries": round(row["total_retries"] / n, 3) if n else None,
            })
        return out

    def adr_regret(self) -> dict:
        rows = self._cx.execute(
            "SELECT regretted FROM adr_outcomes WHERE regretted IS NOT NULL"
        ).fetchall()
        resolved = len(rows)
        regretted = sum(r["regretted"] for r in rows)
        return {
            "resolved": resolved,
            "regretted": regretted,
            "regret_rate": round(regretted / resolved, 3) if resolved else None,
        }

    def adrs_due_for_review(self, today: str) -> list[dict]:
        """ADRs whose review_date has arrived but whose regret is still unknown —
        the deterministic input attention-scan surfaces (B2: adr regret ×
        falsifier-protocol). `today` (ISO YYYY-MM-DD) is passed in so the ledger
        never reads the clock; ISO strings compare lexicographically."""
        rows = self._cx.execute(
            "SELECT adr_id, decision, review_date, falsifier FROM adr_outcomes "
            "WHERE review_date IS NOT NULL AND review_date != '' AND review_date <= ? "
            "AND regretted IS NULL ORDER BY review_date",
            (today,),
        ).fetchall()
        return [
            {"adr_id": r["adr_id"], "decision": r["decision"],
             "review_date": r["review_date"], "falsifier": r["falsifier"]}
            for r in rows
        ]

    def build_count(self) -> int:
        return int(self._cx.execute("SELECT COUNT(*) FROM builds").fetchone()[0])

    def close(self) -> None:
        self._cx.close()

    def __enter__(self) -> "BuildLedger":
        return self

    def __exit__(self, *exc) -> None:
        # Close on exit so a mid-method exception cannot leak the connection
        # (self-review R2 D5). sqlite3.close() is safe to call repeatedly.
        self.close()
