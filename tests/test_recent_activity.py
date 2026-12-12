"""Zeitfenster, Cursor und aktuelle Sichtbarkeit im MCP-Aktivitätsverlauf."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from dashboard import database, mcp_server
from dashboard.audit_log import log_change
from dashboard.mcp_errors import MCPToolError


class ActivityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for key, path in (("DB_DIR", temp.name), ("DB_PATH", temp.name + "/test.db")):
            patcher = patch.object(database, key, Path(path))
            patcher.start()
            self.addCleanup(patcher.stop)
        database.init_db()
        self.db = database.get_db()
        self.addCleanup(self.db.close)
        self.db.execute("INSERT INTO users (username,password_hash) VALUES ('reader','x')")
        self.db.execute("INSERT INTO tasks(name,created_by) VALUES ('first',1),('hidden',1)")
        self.db.execute("INSERT INTO sub_tasks(name,project_id,assigned_to) VALUES ('assigned',1,2)")
        self.db.execute("INSERT INTO sub_tasks(name,project_id) VALUES ('private',1)")
        self.db.commit()
        self.user = {"id": 2, "auth_source": "mcp"}
        token = mcp_server.current_mcp_user.set(self.user)
        self.addCleanup(mcp_server.current_mcp_user.reset, token)
        self.owner = {"id": 1}

    def page(self, **args):
        return mcp_server.recent_activity("2000-01-01T00:00:00Z", **args)

    def test_shift_and_revocation(self):
        self.db.execute("INSERT INTO project_members(project_id,user_id,can_read) VALUES (1,2,1)")
        self.db.commit()
        log_change(self.owner, "sub_task", 1, "update", {
            "status_percent": {"old": 0, "new": 50}, "description": "private text",
        }, reason="Übergabe")
        mcp_server.handoff_add(1, "private text", 1)
        self.db.execute("DELETE FROM sub_tasks WHERE id=2")
        self.db.commit()
        log_change(self.owner, "sub_task", 2, "delete", {"project_id": 1, "name": "private"})
        log_change(self.owner, "task", 2, "create", {"name": "hidden"})
        log_change(self.owner, "mcp_token", 1, "update", {"global_permission": "read"})
        self.db.execute("UPDATE audit_log SET timestamp='2026-12-12 00:00:00'")
        self.db.commit()
        first = self.page(limit=1)
        self.assertEqual(first["items"][0]["action"], "delete")
        self.assertEqual(first["items"][0]["entity_name"], "private")
        log_change(self.owner, "task", 1, "update", {"priority": 7})
        # Gleicher Zeitpunkt und höhere ID während der Pagination.
        self.db.execute("UPDATE audit_log SET timestamp='2026-12-12 00:00:00' WHERE id=(SELECT max(id) FROM audit_log)")
        self.db.commit()
        rest = self.page(limit=2, cursor=first["next_cursor"])
        self.assertEqual([x["entity_type"] for x in rest["items"]], ["sub_task_handoff", "sub_task"])
        self.assertIsNone(rest["next_cursor"])
        change = rest["items"][1]
        self.assertEqual(change["values"], {"status_percent": {"old": 0, "new": 50}})
        self.assertEqual(change["reason"], "Übergabe")
        self.assertNotIn("private text", json.dumps(rest))
        self.db.execute("DELETE FROM project_members")
        self.db.execute("UPDATE sub_tasks SET assigned_to=NULL")
        self.db.commit()
        self.assertEqual(self.page(cursor=first["next_cursor"])["items"], [])
        self.user["global_permission"] = "read"
        self.assertEqual(len(self.page(types=["sub_task"], project_id=1)["items"]), 2)
        self.assertEqual(len(self.page()["items"]), 5)
        self.assertEqual(self.page(until="2026-12-12T01:00:00+01:00")["items"], [])
        self.db.execute("DELETE FROM tasks WHERE id=1")
        self.db.commit()
        self.assertEqual(self.page(project_id=1)["items"], [])

    def test_subtask_only_and_inputs(self):
        log_change(self.owner, "sub_task", 1, "update", {"name": "assigned"})
        log_change(self.owner, "sub_task", 2, "update", {"name": "private"})
        log_change(self.owner, "task", 1, "update", {"name": "parent"})
        self.assertEqual([r["subtask_id"] for r in self.page()["items"]], [1])
        for args in ({"until": "1999-01-01T00:00:00Z"}, {"until": "2026-12-13"}, {"cursor": "invalid"}):
            with self.assertRaises(MCPToolError):
                self.page(**args)

    def test_legacy_audit_migration_is_repeatable(self):
        # Frühere Versionen speicherten Container-IDs und optionale lokale IDs.
        self.db.execute("DROP INDEX idx_activity_project")
        for column in ("activity_project_id", "activity_subtask_id", "activity_entity_id"):
            self.db.execute(f"ALTER TABLE audit_log DROP COLUMN {column}")
        self.db.executemany(
            "INSERT INTO audit_log(actor_type,entity_type,entity_id,action,changes_json) VALUES ('user',?,?,?,?)",
            [
                ("sub_task", 1, "update", '{"description_len":15}'),
                ("sub_task", 99, "delete", '{"project_id":1}'),
                ("sub_task", 98, "update", '{"description_len":1}'),
                ("task_handoff", 1, "create", '{"local_id":23}'),
                ("task_note", 1, "update", '{"content_len":5}'),
                ("task", 1, "file_upload", '{}'),
            ],
        )
        self.db.commit()
        database.init_db()
        database.init_db()
        self.user["global_permission"] = "read"
        items = self.page()["items"]
        self.assertEqual([(r["entity_type"], r["entity_id"]) for r in items],
                         [("task_handoff", 23), ("sub_task", 99), ("sub_task", 1)])
        self.assertEqual(items[2]["changed_fields"], ["description"])

    def test_note_identity_for_upsert_correction_and_delete(self):
        mcp_server.note_write(1, "erster Entwurf", 1)
        mcp_server.note_write(1, "zweiter Entwurf", 1)
        mcp_server.note_delete(1, 1)
        items = self.page(types=["sub_task_note"])["items"]
        self.assertEqual([r["action"] for r in items], ["delete", "update", "update"])
        self.assertIsInstance(items[0]["entity_id"], int)
        self.assertEqual(len({r["entity_id"] for r in items}), 1)
        self.assertNotIn("Entwurf", json.dumps(items))

    def test_names_and_coverage_on_populated_and_empty_pages(self):
        empty = self.page()
        self.assertEqual(empty["items"], [])
        self.assertEqual(empty["coverage"]["source"], "audit_log")
        self.assertEqual(empty["coverage"]["scope"], "visible_recorded_events")
        self.assertIs(empty["coverage"]["completeness_guaranteed"], False)
        self.db.execute("UPDATE users SET vorname='Ada', nachname='Beispiel' WHERE id=2")
        self.db.commit()
        handoff = mcp_server.handoff_add(1, "Vertraulicher Volltext", 1)
        result = self.page()
        self.assertEqual(result["coverage"], empty["coverage"])
        event = result["items"][0]
        self.assertEqual(event["entity_name"], f"Handoff #{handoff['local_id']} · assigned")
        self.assertEqual((event["project_name"], event["subtask_name"]), ("first", "assigned"))
        self.assertEqual(event["actor"]["display_name"], "Ada Beispiel")
        self.assertNotIn("Vertraulicher Volltext", json.dumps(result))
        self.db.execute("UPDATE users SET vorname='', nachname='' WHERE id=2")
        self.db.commit()
        self.assertEqual(self.page()["items"][0]["actor"]["display_name"], "reader")
