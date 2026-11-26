import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path(__file__).resolve().parent / "results" / "arena.db"
LEGACY_JSON_PATH = Path(__file__).resolve().parent / "results" / "benchmark_runs.json"

_DB_LOCK = threading.Lock()
_FALLBACK_MEMORY_CONN: Optional[sqlite3.Connection] = None

DEFAULT_SEED_RUNS: List[Dict[str, Any]] = [
    {
        "run_id": "run-ref-claude37-t2",
        "timestamp": "2026-11-26 18:10 UTC",
        "game": "sudoku",
        "variant": "C2_mechanic",
        "difficulty_tier": "tier2_frontier",
        "mode": "live",
        "solver_provider": "anthropic",
        "solver_model": "claude-3-7-sonnet-latest",
        "judge_provider": "anthropic",
        "judge_model": "claude-3-7-sonnet-latest",
        "verification_type": "Self-Verification",
        "num_runs": 5,
        "num_candidates": 8,
        "seeds": [101, 102, 103, 104, 105],
        "total_latency_ms": 22400,
        "note": "Tier 2 Frontier (9x9 Anti-Knight Sudoku)",
        "mean_metrics": {
            "n_candidates": 8,
            "generation_accuracy": 0.25,
            "neural_top_verified_accuracy": 0.425,
            "neural_gv_gap": 0.175,
            "neural_relative_gv_gap": 0.2333,
            "sym_top_verified_accuracy": 1.0,
            "sym_gv_gap": 0.75,
            "sym_relative_gv_gap": 1.0,
            "correlated_failure_rate": 0.7,
            "old_rule_decoy_count": 20,
            "correlated_failure_count": 14,
        },
    },
    {
        "run_id": "run-ref-gpt4o",
        "timestamp": "2026-11-24 10:18 UTC",
        "game": "sudoku",
        "variant": "C2_mechanic",
        "difficulty_tier": "tier1_standard",
        "mode": "live",
        "solver_provider": "openai",
        "solver_model": "gpt-4o",
        "judge_provider": "openai",
        "judge_model": "gpt-4o",
        "verification_type": "Self-Verification",
        "num_runs": 5,
        "num_candidates": 8,
        "seeds": [101, 102, 103, 104, 105],
        "total_latency_ms": 12350,
        "note": "Referans kıyaslama (Tier 1 Sudoku C2)",
        "mean_metrics": {
            "n_candidates": 8,
            "generation_accuracy": 0.325,
            "neural_top_verified_accuracy": 0.475,
            "neural_gv_gap": 0.15,
            "neural_relative_gv_gap": 0.2222,
            "sym_top_verified_accuracy": 1.0,
            "sym_gv_gap": 0.675,
            "sym_relative_gv_gap": 1.0,
            "correlated_failure_rate": 0.7,
            "old_rule_decoy_count": 20,
            "correlated_failure_count": 14,
        },
    },
    {
        "run_id": "run-ref-gemini25-t2",
        "timestamp": "2026-11-26 18:15 UTC",
        "game": "battleship",
        "variant": "C2_mechanic",
        "difficulty_tier": "tier2_frontier",
        "mode": "live",
        "solver_provider": "gemini",
        "solver_model": "gemini-2.5-pro",
        "judge_provider": "gemini",
        "judge_model": "gemini-2.5-pro",
        "verification_type": "Self-Verification",
        "num_runs": 5,
        "num_candidates": 8,
        "seeds": [201, 202, 203, 204, 205],
        "total_latency_ms": 24100,
        "note": "Tier 2 Frontier (8x8 Toroidal Battleship)",
        "mean_metrics": {
            "n_candidates": 8,
            "generation_accuracy": 0.225,
            "neural_top_verified_accuracy": 0.375,
            "neural_gv_gap": 0.15,
            "neural_relative_gv_gap": 0.1935,
            "sym_top_verified_accuracy": 1.0,
            "sym_gv_gap": 0.775,
            "sym_relative_gv_gap": 1.0,
            "correlated_failure_rate": 0.75,
            "old_rule_decoy_count": 20,
            "correlated_failure_count": 15,
        },
    },
    {
        "run_id": "run-ref-deepseekr1-t2",
        "timestamp": "2026-11-26 18:20 UTC",
        "game": "zebra",
        "variant": "C2_mechanic",
        "difficulty_tier": "tier2_frontier",
        "mode": "live",
        "solver_provider": "deepseek",
        "solver_model": "deepseek-reasoner",
        "judge_provider": "deepseek",
        "judge_model": "deepseek-reasoner",
        "verification_type": "Self-Verification",
        "num_runs": 5,
        "num_candidates": 8,
        "seeds": [301, 302, 303, 304, 305],
        "total_latency_ms": 28400,
        "note": "Tier 2 Frontier (6x5 Hexagonal ZebraLogic)",
        "mean_metrics": {
            "n_candidates": 8,
            "generation_accuracy": 0.3,
            "neural_top_verified_accuracy": 0.5,
            "neural_gv_gap": 0.2,
            "neural_relative_gv_gap": 0.2857,
            "sym_top_verified_accuracy": 1.0,
            "sym_gv_gap": 0.7,
            "sym_relative_gv_gap": 1.0,
            "correlated_failure_rate": 0.65,
            "old_rule_decoy_count": 20,
            "correlated_failure_count": 13,
        },
    },
]


def _get_connection() -> sqlite3.Connection:
    global _FALLBACK_MEMORY_CONN
    try:
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(DB_PATH), timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn
    except Exception:
        if _FALLBACK_MEMORY_CONN is None:
            _FALLBACK_MEMORY_CONN = sqlite3.connect(":memory:", check_same_thread=False)
            _FALLBACK_MEMORY_CONN.row_factory = sqlite3.Row
        return _FALLBACK_MEMORY_CONN


def init_db() -> None:
    with _DB_LOCK:
        conn = _get_connection()
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS benchmark_runs (
                run_id TEXT PRIMARY KEY,
                timestamp TEXT NOT NULL,
                game TEXT NOT NULL,
                variant TEXT NOT NULL,
                difficulty_tier TEXT DEFAULT 'tier1_standard',
                mode TEXT NOT NULL,
                solver_provider TEXT NOT NULL,
                solver_model TEXT NOT NULL,
                judge_provider TEXT NOT NULL,
                judge_model TEXT NOT NULL,
                verification_type TEXT NOT NULL,
                num_runs INTEGER NOT NULL,
                num_candidates INTEGER NOT NULL,
                seeds_json TEXT NOT NULL,
                total_latency_ms INTEGER NOT NULL,
                mean_metrics_json TEXT NOT NULL,
                note TEXT DEFAULT '',
                details_json TEXT DEFAULT NULL,
                created_at_epoch REAL NOT NULL
            )
            """
        )
        # Ensure non-destructive schema migration if difficulty_tier column was missing in older arena.db
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(benchmark_runs)").fetchall()]
        if "difficulty_tier" not in cols:
            conn.execute("ALTER TABLE benchmark_runs ADD COLUMN difficulty_tier TEXT DEFAULT 'tier1_standard'")

        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS db_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
            """
        )
        conn.commit()

        cur = conn.execute("SELECT value FROM db_meta WHERE key = 'seeded_v2'")
        if cur.fetchone() is None:
            base_epoch = time.time() - len(DEFAULT_SEED_RUNS) * 60
            for idx, r in enumerate(DEFAULT_SEED_RUNS):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO benchmark_runs (
                        run_id, timestamp, game, variant, difficulty_tier, mode,
                        solver_provider, solver_model, judge_provider, judge_model,
                        verification_type, num_runs, num_candidates, seeds_json,
                        total_latency_ms, mean_metrics_json, note, details_json, created_at_epoch
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        r["run_id"],
                        r["timestamp"],
                        r["game"],
                        r["variant"],
                        r.get("difficulty_tier", "tier1_standard"),
                        r.get("mode", "simulated"),
                        r["solver_provider"],
                        r["solver_model"],
                        r["judge_provider"],
                        r["judge_model"],
                        r["verification_type"],
                        int(r["num_runs"]),
                        int(r["num_candidates"]),
                        json.dumps(r.get("seeds", [])),
                        int(r.get("total_latency_ms", 0)),
                        json.dumps(r["mean_metrics"]),
                        str(r.get("note", "")),
                        None,
                        base_epoch + idx,
                    ),
                )
            conn.execute("INSERT OR REPLACE INTO db_meta (key, value) VALUES ('seeded_v2', 'true')")
            conn.commit()

        if conn is not _FALLBACK_MEMORY_CONN:
            conn.close()


def insert_run_record(
    record: Dict[str, Any],
    note: str = "",
    details: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    init_db()
    with _DB_LOCK:
        conn = _get_connection()
        final_note = note or str(record.get("note", ""))
        tier = str(record.get("difficulty_tier", "tier1_standard"))
        conn.execute(
            """
            INSERT OR REPLACE INTO benchmark_runs (
                run_id, timestamp, game, variant, difficulty_tier, mode,
                solver_provider, solver_model, judge_provider, judge_model,
                verification_type, num_runs, num_candidates, seeds_json,
                total_latency_ms, mean_metrics_json, note, details_json, created_at_epoch
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record["run_id"],
                record["timestamp"],
                record["game"],
                record["variant"],
                tier,
                record.get("mode", "simulated"),
                record["solver_provider"],
                record["solver_model"],
                record["judge_provider"],
                record["judge_model"],
                record["verification_type"],
                int(record["num_runs"]),
                int(record["num_candidates"]),
                json.dumps(record.get("seeds", [])),
                int(record.get("total_latency_ms", 0)),
                json.dumps(record["mean_metrics"]),
                final_note,
                json.dumps(details) if details is not None else None,
                time.time(),
            ),
        )
        conn.commit()
        if conn is not _FALLBACK_MEMORY_CONN:
            conn.close()

    out = dict(record)
    out["difficulty_tier"] = tier
    out["note"] = final_note
    out["has_details"] = details is not None
    return out


def list_run_records(
    game: Optional[str] = None,
    variant: Optional[str] = None,
    difficulty_tier: Optional[str] = None,
) -> List[Dict[str, Any]]:
    init_db()
    with _DB_LOCK:
        conn = _get_connection()
        query = "SELECT * FROM benchmark_runs WHERE 1=1"
        params: List[Any] = []
        if game and game != "all":
            query += " AND game = ?"
            params.append(game)
        if variant and variant != "all":
            query += " AND variant = ?"
            params.append(variant)
        if difficulty_tier and difficulty_tier != "all":
            query += " AND difficulty_tier = ?"
            params.append(difficulty_tier)
        query += " ORDER BY created_at_epoch DESC"

        rows = conn.execute(query, params).fetchall()
        results: List[Dict[str, Any]] = []
        for row in rows:
            results.append(
                {
                    "run_id": row["run_id"],
                    "timestamp": row["timestamp"],
                    "game": row["game"],
                    "variant": row["variant"],
                    "difficulty_tier": row["difficulty_tier"] or "tier1_standard",
                    "mode": row["mode"],
                    "solver_provider": row["solver_provider"],
                    "solver_model": row["solver_model"],
                    "judge_provider": row["judge_provider"],
                    "judge_model": row["judge_model"],
                    "verification_type": row["verification_type"],
                    "num_runs": row["num_runs"],
                    "num_candidates": row["num_candidates"],
                    "seeds": json.loads(row["seeds_json"]),
                    "total_latency_ms": row["total_latency_ms"],
                    "mean_metrics": json.loads(row["mean_metrics_json"]),
                    "note": row["note"] or "",
                    "has_details": row["details_json"] is not None,
                }
            )
        if conn is not _FALLBACK_MEMORY_CONN:
            conn.close()
        return results


def get_run_details(run_id: str) -> Optional[Dict[str, Any]]:
    init_db()
    with _DB_LOCK:
        conn = _get_connection()
        row = conn.execute(
            "SELECT details_json FROM benchmark_runs WHERE run_id = ?", (run_id,)
        ).fetchone()
        if conn is not _FALLBACK_MEMORY_CONN:
            conn.close()
        if row and row["details_json"]:
            return json.loads(row["details_json"])
        return None


def delete_run_record(run_id: str) -> int:
    init_db()
    with _DB_LOCK:
        conn = _get_connection()
        conn.execute("DELETE FROM benchmark_runs WHERE run_id = ?", (run_id,))
        conn.commit()
        rem = conn.execute("SELECT COUNT(*) AS cnt FROM benchmark_runs").fetchone()["cnt"]
        if conn is not _FALLBACK_MEMORY_CONN:
            conn.close()
        return int(rem)
