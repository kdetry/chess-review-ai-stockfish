from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Optional

from .models import GameReview


def compute_game_id(pgn: str, depth: int) -> str:
    normalized = " ".join(pgn.strip().split())
    raw = f"{normalized}|d={depth}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


class ReviewCache:
    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reviews (
                    game_id TEXT PRIMARY KEY,
                    white TEXT,
                    black TEXT,
                    result TEXT,
                    date TEXT,
                    depth INTEGER,
                    opening_name TEXT,
                    accuracy_white REAL,
                    accuracy_black REAL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS reports (
                    cache_key TEXT PRIMARY KEY,
                    pdf_bytes BLOB NOT NULL,
                    filename TEXT NOT NULL,
                    html TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS batch_reports (
                    batch_id TEXT PRIMARY KEY,
                    username TEXT NOT NULL,
                    game_count INTEGER NOT NULL,
                    filter_time_class TEXT NOT NULL,
                    avg_accuracy REAL NOT NULL,
                    win_rate REAL NOT NULL,
                    payload TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS batch_pdfs (
                    cache_key TEXT PRIMARY KEY,
                    pdf_bytes BLOB NOT NULL,
                    filename TEXT NOT NULL,
                    html TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def get(self, game_id: str) -> Optional[GameReview]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload FROM reviews WHERE game_id = ?", (game_id,)
            ).fetchone()
        if not row:
            return None
        try:
            return GameReview.model_validate_json(row[0])
        except Exception:
            return None

    def put(self, review: GameReview) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO reviews (
                    game_id, white, black, result, date, depth, opening_name,
                    accuracy_white, accuracy_black, payload, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    review.game_id,
                    review.metadata.white,
                    review.metadata.black,
                    review.metadata.result,
                    review.metadata.date,
                    review.depth,
                    review.metadata.opening_name,
                    review.summary_white.accuracy,
                    review.summary_black.accuracy,
                    review.model_dump_json(),
                    review.analyzed_at,
                ),
            )
            conn.commit()

    def list_recent(self, limit: int = 15) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT game_id, white, black, result, date, depth, opening_name,
                       accuracy_white, accuracy_black, created_at
                FROM reviews
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "game_id": r[0],
                "white": r[1],
                "black": r[2],
                "result": r[3],
                "date": r[4],
                "depth": r[5],
                "opening_name": r[6],
                "accuracy_white": r[7],
                "accuracy_black": r[8],
                "created_at": r[9],
            }
            for r in rows
        ]

    def get_report(self, cache_key: str) -> Optional[tuple[bytes, str, str]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT pdf_bytes, filename, html FROM reports WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
        if not row:
            return None
        return bytes(row[0]), str(row[1]), str(row[2])

    def put_report(
        self, cache_key: str, pdf_bytes: bytes, filename: str, html: str, created_at: str
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO reports (cache_key, pdf_bytes, filename, html, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (cache_key, pdf_bytes, filename, html, created_at),
            )
            conn.commit()

    def put_batch_report(self, batch_id: str, username: str, game_count: int, filter_time_class: str, avg_accuracy: float, win_rate: float, payload: str, created_at: str) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO batch_reports (
                    batch_id, username, game_count, filter_time_class,
                    avg_accuracy, win_rate, payload, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (batch_id, username, game_count, filter_time_class, avg_accuracy, win_rate, payload, created_at),
            )
            # Invalidate any previously rendered PDFs for this batch so fresh Gemini commentary always shows up
            conn.execute(
                "DELETE FROM batch_pdfs WHERE cache_key LIKE ?",
                (f"{batch_id}:%",),
            )
            conn.commit()

    def get_batch_report(self, batch_id: str) -> Optional[str]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload FROM batch_reports WHERE batch_id = ?", (batch_id,)
            ).fetchone()
        return str(row[0]) if row else None

    def list_batch_reports(self, limit: int = 15) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT batch_id, username, game_count, filter_time_class,
                       avg_accuracy, win_rate, created_at
                FROM batch_reports
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "batch_id": r[0],
                "username": r[1],
                "game_count": r[2],
                "filter_time_class": r[3],
                "avg_accuracy": r[4],
                "win_rate": r[5],
                "created_at": r[6],
            }
            for r in rows
        ]

    def get_batch_pdf(self, cache_key: str) -> Optional[tuple[bytes, str, str]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT pdf_bytes, filename, html FROM batch_pdfs WHERE cache_key = ?",
                (cache_key,),
            ).fetchone()
        if not row:
            return None
        return bytes(row[0]), str(row[1]), str(row[2])

    def put_batch_pdf(
        self, cache_key: str, pdf_bytes: bytes, filename: str, html: str, created_at: str
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO batch_pdfs (cache_key, pdf_bytes, filename, html, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (cache_key, pdf_bytes, filename, html, created_at),
            )
            conn.commit()
