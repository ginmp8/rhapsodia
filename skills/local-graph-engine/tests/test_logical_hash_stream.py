"""Exact compatibility checks for a streamed logical_hash implementation."""
import math
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from graph_common import canonical, digest
from graph_store import logical_hash

TABLES = [
    ("sources", "uri,kind,content_hash,metadata_json"),
    ("nodes", "id,kind,label,properties_json"),
    ("edges", "id,source_node_id,target_node_id,relation,directed,properties_json"),
    ("node_aliases", "alias,node_id,source_id"),
    ("node_evidence", "id,node_id,source_id,provenance,confidence,locator,status,details_json"),
    ("edge_evidence", "id,edge_id,source_id,provenance,confidence,locator,status,details_json"),
]

SCHEMA = [
    "CREATE TABLE sources(uri,kind,content_hash,metadata_json)",
    "CREATE TABLE nodes(id,kind,label,properties_json)",
    "CREATE TABLE edges(id,source_node_id,target_node_id,relation,directed,properties_json)",
    "CREATE TABLE node_aliases(alias,node_id,source_id)",
    "CREATE TABLE node_evidence(id,node_id,source_id,provenance,confidence,locator,status,details_json)",
    "CREATE TABLE edge_evidence(id,edge_id,source_id,provenance,confidence,locator,status,details_json)",
]


def old_logical_hash(con):
    return digest({t: sorted([list(r) for r in con.execute(f"SELECT {cols} FROM {t}")], key=canonical) for t, cols in TABLES})


def fixture_rows():
    return {
        "sources": [
            ("test://unicode/café-日本-😀", "kind\tline\n\"quote\"\\\u0001", None, '{"z":null,"a":"é"}'),
            ("test://zzz", "plain", None, "{}"),
        ],
        "nodes": [
            ("n:1", "entity", "café\n\"q\"\\\t\u0001 日本語 😀", '{"nil":null,"unicode":"é"}'),
            ("n:2", "entity", "", "{}"),
            ("n:10", "entity", "line\r\n tab\t", '{"v":null}'),
        ],
        "edges": [
            ("e:1", "n:1", "n:2", "rel\n\"\\", 1, '{"nil":null}'),
            ("e:2", "n:2", "n:1", "rel\t2", 0, "{}"),
        ],
        "node_aliases": [
            ("alias-é", "n:1", "s:1"),
            ("alias\tline\n\"\\", "n:2", "s:2"),
        ],
        "node_evidence": [
            ("nev:1", "n:1", "s:1", "prov\n\"\\", -0.0, None, "accepted", '{"nil":null,"x":1.5}'),
            ("nev:2", "n:1", "s:2", "prov2", 0.0, "loc:é\t\"\\", "ambiguous", "{}"),
            ("nev:3", "n:2", "s:1", "prov3", 1.25, None, "stale", '{"k":0.1}'),
        ],
        "edge_evidence": [
            ("eev:1", "e:1", "s:1", "prov\n\"\\", -0.0, None, "accepted", '{"nil":null,"x":1.5}'),
            ("eev:2", "e:1", "s:2", "prov2", 0.0, "loc:é\t\"\\", "ambiguous", "{}"),
            ("eev:3", "e:2", "s:1", "prov3", 2.5, None, "rejected", '{"k":0.1}'),
        ],
    }


def insert_rows(con, rows, reverse=False):
    for table, _ in TABLES:
        values = list(rows.get(table, []))
        if reverse:
            values.reverse()
        for row in values:
            con.execute(f"INSERT INTO {table} VALUES({','.join('?' for _ in row)})", row)


def build_connection(rows, reverse=False, row_factory=None):
    con = sqlite3.connect(":memory:")
    for statement in SCHEMA:
        con.execute(statement)
    insert_rows(con, rows, reverse=reverse)
    if row_factory is not None:
        con.row_factory = row_factory
    return con


class LogicalHashStreamTests(unittest.TestCase):
    def test_empty_database_matches_old_reference(self):
        rows = {table: [] for table, _ in TABLES}
        for factory in (None, sqlite3.Row):
            con = build_connection(rows, row_factory=factory)
            try:
                expected = old_logical_hash(con)
                self.assertEqual(logical_hash(con), expected)
                self.assertEqual(len(expected), 64)
            finally:
                con.close()

    def test_synthetic_rows_match_old_reference(self):
        rows = fixture_rows()
        for factory in (None, sqlite3.Row):
            con = build_connection(rows, row_factory=factory)
            try:
                confidence = con.execute("SELECT confidence FROM node_evidence WHERE id='nev:1'").fetchone()[0]
                self.assertLess(math.copysign(1.0, confidence), 0.0)
                expected = old_logical_hash(con)
                self.assertEqual(logical_hash(con), expected)
                self.assertEqual(len(expected), 64)
            finally:
                con.close()

    def test_insertion_order_matches_old_reference(self):
        rows = fixture_rows()
        forward = build_connection(rows)
        reverse = build_connection(rows, reverse=True)
        try:
            forward_hash = logical_hash(forward)
            reverse_hash = logical_hash(reverse)
            self.assertEqual(forward_hash, old_logical_hash(forward))
            self.assertEqual(reverse_hash, old_logical_hash(reverse))
            self.assertEqual(forward_hash, reverse_hash)
        finally:
            forward.close()
            reverse.close()

    def test_nan_rejected(self):
        class NaNConnection:
            def execute(self, sql):
                return [[float("nan")]]

        con = NaNConnection()
        with self.assertRaises(ValueError):
            old_logical_hash(con)
        with self.assertRaises(ValueError):
            logical_hash(con)

    def test_logical_hash_does_not_write(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "logical-hash.db"
            con = sqlite3.connect(path)
            try:
                for statement in SCHEMA:
                    con.execute(statement)
                insert_rows(con, fixture_rows())
                con.commit()
                before = path.read_bytes()
                changes = con.total_changes
                value = logical_hash(con)
                self.assertEqual(len(value), 64)
                self.assertEqual(con.total_changes, changes)
            finally:
                con.close()
            self.assertEqual(path.read_bytes(), before)
            ro = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
            try:
                self.assertEqual(logical_hash(ro), value)
                self.assertEqual(ro.total_changes, 0)
            finally:
                ro.close()
            self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
