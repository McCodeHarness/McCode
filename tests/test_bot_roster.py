"""Tests for bot_roster.py — standard library unittest only."""

import os
import sqlite3
import tempfile
import threading
import unittest

from mccode import bot_roster as br


def mem_conn():
    conn = sqlite3.connect(":memory:", timeout=5)
    conn.row_factory = sqlite3.Row
    br.init_schema(conn)
    return conn


def file_conn(path):
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=10000")
    br.init_schema(conn)
    return conn


def make(conn, name="Alpha", **kw):
    kw.setdefault("model_profile_id", "profile-1")
    return br.create_bot(conn, name, **kw)


class TestSchema(unittest.TestCase):
    def test_init_is_repeatable(self):
        conn = mem_conn()
        br.init_schema(conn)
        br.init_schema(conn)  # must not raise or wipe data
        bot = make(conn)
        br.init_schema(conn)
        self.assertEqual(br.get_bot(conn, bot["id"])["name"], "Alpha")
        conn.close()

    def test_unrelated_tables_preserved(self):
        conn = mem_conn()
        conn.execute("CREATE TABLE other_stuff (id INTEGER PRIMARY KEY, v TEXT)")
        conn.execute("INSERT INTO other_stuff (v) VALUES ('keepme')")
        conn.commit()
        br.init_schema(conn)
        br.init_schema(conn)
        row = conn.execute("SELECT v FROM other_stuff").fetchone()
        self.assertEqual(row["v"], "keepme")
        conn.close()


class TestCRUD(unittest.TestCase):
    def setUp(self):
        self.conn = mem_conn()

    def tearDown(self):
        self.conn.close()

    def test_create_and_get(self):
        bot = make(self.conn, role="helper", instructions="be nice",
                   allowed_builtin_tools=["read", "grep"],
                   allowed_mcp_servers=["github"])
        self.assertEqual(len(bot["id"]), 32)
        fetched = br.get_bot(self.conn, bot["id"])
        self.assertEqual(fetched["role"], "helper")
        self.assertEqual(fetched["instructions"], "be nice")
        self.assertEqual(fetched["allowed_builtin_tools"], ["read", "grep"])
        self.assertEqual(fetched["allowed_mcp_servers"], ["github"])
        self.assertFalse(fetched["is_manager"])
        self.assertEqual(fetched["created_at"], fetched["updated_at"])

    def test_stable_id_and_list(self):
        a = make(self.conn, "Alpha")
        b = make(self.conn, "beta")
        self.assertNotEqual(a["id"], b["id"])
        br.update_bot(self.conn, a["id"], role="new role")
        self.assertEqual(br.get_bot(self.conn, a["id"])["id"], a["id"])  # id unchanged
        names = [x["name"] for x in br.list_bots(self.conn)]
        self.assertEqual(names, ["Alpha", "beta"])

    def test_find_by_name_case_insensitive(self):
        make(self.conn, "Alpha")
        self.assertIsNotNone(br.find_by_name(self.conn, "ALPHA"))
        self.assertIsNotNone(br.find_by_name(self.conn, "alpha"))
        self.assertIsNone(br.find_by_name(self.conn, "nope"))

    def test_update_fields(self):
        bot = make(self.conn)
        updated = br.update_bot(
            self.conn, bot["id"], name="Gamma", role="r2",
            instructions="i2", model_profile_id="p2",
            allowed_builtin_tools=["exec"], allowed_mcp_servers=["fs", "web"])
        self.assertEqual(updated["name"], "Gamma")
        self.assertEqual(updated["model_profile_id"], "p2")
        self.assertEqual(updated["allowed_builtin_tools"], ["exec"])
        self.assertEqual(updated["allowed_mcp_servers"], ["fs", "web"])
        self.assertGreaterEqual(updated["updated_at"], bot["updated_at"])

    def test_delete(self):
        bot = make(self.conn)
        br.delete_bot(self.conn, bot["id"])
        with self.assertRaises(br.NotFoundError):
            br.get_bot(self.conn, bot["id"])

    def test_delete_missing_raises(self):
        with self.assertRaises(br.NotFoundError):
            br.delete_bot(self.conn, "0" * 32)

    def test_get_missing_raises(self):
        with self.assertRaises(br.NotFoundError):
            br.get_bot(self.conn, "f" * 32)


class TestValidation(unittest.TestCase):
    def setUp(self):
        self.conn = mem_conn()

    def tearDown(self):
        self.conn.close()

    def test_empty_name_rejected(self):
        for bad in ("", "   ", None, 42):
            with self.assertRaises(br.ValidationError):
                make(self.conn, bad)

    def test_empty_model_profile_rejected(self):
        with self.assertRaises(br.ValidationError):
            make(self.conn, "X", model_profile_id="")
        with self.assertRaises(br.ValidationError):
            make(self.conn, "X", model_profile_id=None)

    def test_bad_tool_lists_rejected(self):
        with self.assertRaises(br.ValidationError):
            make(self.conn, "X", allowed_builtin_tools="read")  # not a list
        with self.assertRaises(br.ValidationError):
            make(self.conn, "X", allowed_mcp_servers=["ok", ""])
        with self.assertRaises(br.ValidationError):
            make(self.conn, "X", allowed_builtin_tools=[123])

    def test_duplicate_name_case_insensitive(self):
        make(self.conn, "Alpha")
        with self.assertRaises(br.DuplicateNameError):
            make(self.conn, "ALPHA")
        with self.assertRaises(br.DuplicateNameError):
            make(self.conn, "  alpha  ")

    def test_rename_to_existing_rejected(self):
        make(self.conn, "Alpha")
        b = make(self.conn, "Beta")
        with self.assertRaises(br.DuplicateNameError):
            br.update_bot(self.conn, b["id"], name="alpha")

    def test_unknown_update_fields_rejected(self):
        bot = make(self.conn)
        with self.assertRaises(br.ValidationError):
            br.update_bot(self.conn, bot["id"], id="hacked")
        with self.assertRaises(br.ValidationError):
            br.update_bot(self.conn, bot["id"], created_at="x")
        with self.assertRaises(br.ValidationError):
            br.update_bot(self.conn, bot["id"])

    def test_credential_fields_rejected(self):
        bot = make(self.conn)
        for key in ("api_key", "secret", "password", "token", "credentials"):
            with self.assertRaises(br.ValidationError):
                br.update_bot(self.conn, bot["id"], **{key: "x"})

    def test_no_credential_columns_in_schema(self):
        cols = {r["name"] for r in self.conn.execute("PRAGMA table_info(bot_roster)")}
        for bad in ("api_key", "secret", "password", "token", "credentials"):
            self.assertNotIn(bad, cols)

    def test_update_missing_bot_raises(self):
        with self.assertRaises(br.NotFoundError):
            br.update_bot(self.conn, "a" * 32, role="x")

    def test_failed_update_is_transactional(self):
        """A rename that collides must leave the original row untouched."""
        make(self.conn, "Alpha", role="orig")
        b = make(self.conn, "Beta")
        before = br.get_bot(self.conn, b["id"])
        with self.assertRaises(br.DuplicateNameError):
            br.update_bot(self.conn, b["id"], name="ALPHA", role="changed")
        after = br.get_bot(self.conn, b["id"])
        self.assertEqual(after["name"], before["name"])
        self.assertEqual(after["role"], before["role"])


class TestManager(unittest.TestCase):
    def setUp(self):
        self.conn = mem_conn()

    def tearDown(self):
        self.conn.close()

    def test_no_manager_initially(self):
        make(self.conn)
        self.assertIsNone(br.get_manager(self.conn))

    def test_set_and_get_manager(self):
        a = make(self.conn, "Alpha")
        br.set_manager(self.conn, a["id"])
        mgr = br.get_manager(self.conn)
        self.assertEqual(mgr["id"], a["id"])
        self.assertTrue(mgr["is_manager"])

    def test_only_one_manager_via_create(self):
        a = make(self.conn, "Alpha", is_manager=True)
        b = make(self.conn, "Beta", is_manager=True)
        mgr = br.get_manager(self.conn)
        self.assertEqual(mgr["id"], b["id"])
        self.assertFalse(br.get_bot(self.conn, a["id"])["is_manager"])

    def test_manager_replacement(self):
        a = make(self.conn, "Alpha")
        b = make(self.conn, "Beta")
        br.set_manager(self.conn, a["id"])
        br.set_manager(self.conn, b["id"])
        self.assertEqual(br.get_manager(self.conn)["id"], b["id"])
        self.assertFalse(br.get_bot(self.conn, a["id"])["is_manager"])
        rows = self.conn.execute(
            "SELECT COUNT(*) c FROM bot_roster WHERE is_manager != 0").fetchone()
        self.assertEqual(rows["c"], 1)

    def test_update_is_manager_promotes_and_demotes(self):
        a = make(self.conn, "Alpha", is_manager=True)
        b = make(self.conn, "Beta")
        br.update_bot(self.conn, b["id"], is_manager=True)
        self.assertEqual(br.get_manager(self.conn)["id"], b["id"])
        self.assertFalse(br.get_bot(self.conn, a["id"])["is_manager"])

    def test_delete_manager_rejected(self):
        a = make(self.conn, "Alpha", is_manager=True)
        with self.assertRaises(br.ManagerError):
            br.delete_bot(self.conn, a["id"])
        # still there
        self.assertEqual(br.get_bot(self.conn, a["id"])["name"], "Alpha")

    def test_delete_manager_after_replacement(self):
        a = make(self.conn, "Alpha", is_manager=True)
        b = make(self.conn, "Beta")
        br.set_manager(self.conn, b["id"])
        br.delete_bot(self.conn, a["id"])  # now allowed
        with self.assertRaises(br.NotFoundError):
            br.get_bot(self.conn, a["id"])
        self.assertEqual(br.get_manager(self.conn)["id"], b["id"])

    def test_delete_manager_after_clear(self):
        a = make(self.conn, "Alpha", is_manager=True)
        br.clear_manager(self.conn)
        self.assertIsNone(br.get_manager(self.conn))
        br.delete_bot(self.conn, a["id"])
        with self.assertRaises(br.NotFoundError):
            br.get_bot(self.conn, a["id"])

    def test_clear_manager_idempotent(self):
        br.clear_manager(self.conn)  # no manager at all — must not raise
        self.assertIsNone(br.get_manager(self.conn))


class TestPersistenceAndConcurrency(unittest.TestCase):
    def test_persistence_across_connections(self):
        with tempfile.TemporaryDirectory(dir=".") as td:
            path = os.path.join(td, "roster.sqlite")
            c1 = file_conn(path)
            bot = make(c1, "Alpha", role="persistent")
            br.set_manager(c1, bot["id"])
            c1.close()
            c2 = file_conn(path)
            fetched = br.get_bot(c2, bot["id"])
            self.assertEqual(fetched["role"], "persistent")
            self.assertTrue(fetched["is_manager"])
            c2.close()

    def test_concurrent_connections(self):
        """Two connections to the same file: writes from one are visible to
        the other, and concurrent writers don't corrupt or deadlock."""
        with tempfile.TemporaryDirectory(dir=".") as td:
            path = os.path.join(td, "roster.sqlite")
            writer = file_conn(path)
            reader = file_conn(path)

            seed = make(writer, "Seed")
            writer.commit()
            self.assertEqual(br.get_bot(reader, seed["id"])["name"], "Seed")

            errors = []

            def write_bots(prefix):
                try:
                    conn = file_conn(path)
                    for i in range(10):
                        make(conn, f"{prefix}-{i}")
                    conn.close()
                except Exception as exc:  # pragma: no cover
                    errors.append(exc)

            threads = [threading.Thread(target=write_bots, args=(f"t{n}",))
                       for n in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join(timeout=30)

            self.assertEqual(errors, [])
            bots = br.list_bots(reader)
            self.assertEqual(len(bots), 41)  # 1 seed + 40 written
            self.assertEqual(len({b["name"].casefold() for b in bots}), 41)
            writer.close()
            reader.close()

    def test_concurrent_manager_race_leaves_one_manager(self):
        """Two connections racing to set different managers must never leave
        two managers designated."""
        with tempfile.TemporaryDirectory(dir=".") as td:
            path = os.path.join(td, "roster.sqlite")
            setup = file_conn(path)
            a = make(setup, "Alpha")
            b = make(setup, "Beta")
            setup.close()

            def mgr_loop(bot_id):
                conn = file_conn(path)
                for _ in range(20):
                    br.set_manager(conn, bot_id)
                conn.close()

            t1 = threading.Thread(target=mgr_loop, args=(a["id"],))
            t2 = threading.Thread(target=mgr_loop, args=(b["id"],))
            t1.start(); t2.start()
            t1.join(timeout=30); t2.join(timeout=30)

            check = file_conn(path)
            count = check.execute(
                "SELECT COUNT(*) c FROM bot_roster WHERE is_manager != 0"
            ).fetchone()["c"]
            self.assertEqual(count, 1)
            check.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
