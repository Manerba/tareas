"""Rechtegefilterter Verlauf der protokollierten fachlichen Änderungen."""

import json
from datetime import datetime, timezone
from typing import Literal, get_args

from dashboard.errors import ApplicationError
from dashboard.permissions import task_visibility_sql

ActivityType = Literal["task", "sub_task", "task_note", "sub_task_note", "task_handoff", "sub_task_handoff"]
ACTIVITY_TYPES = get_args(ActivityType)
ACTIVITY_ACTIONS = ("create", "update", "delete", "status_change", "move")
FIELDS = frozenset({
    "name", "task_type", "priority", "deadline", "area_id", "parent_subtask_id",
    "status", "status_percent", "description", "assigned_to", "position_number",
    "predecessor_ids", "depends_on_project", "nextcloud_path", "file_storage_type",
})


def record_scope(db, event_id=None):
    """IDs im Audit bezeichnen je nach Typ das Objekt oder seinen Container.

    Die gleiche Zuordnung gilt für neue Ereignisse und den einmaligen Backfill.
    Nicht mehr auflösbare historische Ereignisse haben keinen Projektbezug.
    """
    subtask = "entity_type IN ('sub_task', 'sub_task_note', 'sub_task_handoff')"
    changes = "CASE WHEN json_valid(changes_json) THEN changes_json END"
    args = [*ACTIVITY_TYPES, *ACTIVITY_ACTIONS]
    if event_id is not None:
        args.append(event_id)
    db.execute(f"""
        UPDATE audit_log SET
            activity_project_id = CASE WHEN {subtask} THEN coalesce(
                (SELECT project_id FROM sub_tasks WHERE id = audit_log.entity_id),
                CASE WHEN entity_type = 'sub_task' AND action IN ('create', 'delete')
                     THEN json_extract({changes}, '$.project_id') END)
                ELSE entity_id END,
            activity_subtask_id = CASE WHEN {subtask} THEN entity_id END,
            activity_entity_id = CASE WHEN entity_type IN ('task', 'sub_task') THEN entity_id
                ELSE json_extract({changes}, '$.local_id') END
        WHERE entity_type IN ({','.join('?' for _ in ACTIVITY_TYPES)})
          AND action IN ({','.join('?' for _ in ACTIVITY_ACTIONS)})
          {"AND id = ?" if event_id is not None else ""}
    """, args)


def _utc(value, field):
    try:
        if 'T' not in value:
            raise ValueError
        parsed = datetime.fromisoformat(value.replace('Z', '+00:00'))
        if parsed.tzinfo is None:
            raise ValueError
        return parsed.astimezone(timezone.utc).replace(tzinfo=None).isoformat(sep=" ")
    except (ValueError, OverflowError):
        raise ApplicationError(400, "ISO-8601-Zeitpunkt mit Zeitzone erforderlich",
                               code="invalid_activity_time", field=field) from None


def _event(row):
    try:
        changes = json.loads(row["changes_json"] or "{}")
    except ValueError:
        changes = {}
    if not isinstance(changes, dict):
        changes = {}
    fields = FIELDS.intersection(changes)
    if row["entity_type"] not in ("task", "sub_task"):
        fields = {"content"}
    elif "description_len" in changes:
        fields = fields | {"description"}
    if row["action"] == "move":
        fields = fields | {"position_number"}
    values = {}
    for key in fields.intersection(("status", "status_percent", "assigned_to")):
        change = changes[key]
        if not isinstance(change, dict):
            change = {"new": change}
        values[key] = {k: v for k, v in change.items() if k in ("old", "new")
                       and (v is None or isinstance(v, (int, str)))}
    entity_type = row["entity_type"]
    subtask_name = row["subtask_name"]
    if entity_type == "sub_task" and subtask_name is None:
        # Löschereignisse enthalten den vor dem Löschen gelesenen Namen.
        name = changes.get("name")
        if isinstance(name, dict):
            name = name.get("new")
        if isinstance(name, str):
            subtask_name = name
    scope_name = row["project_name"] if row["activity_subtask_id"] is None else subtask_name
    entity_name = scope_name
    if entity_type not in ("task", "sub_task"):
        kind = "Handoff" if entity_type.endswith("_handoff") else "Notiz"
        entity_name = f"{kind} #{row['activity_entity_id']}"
        if scope_name:
            entity_name += f" · {scope_name}"
    actor_name = row["actor_name"]
    if row["actor_type"] == "system":
        actor_name = "System"
    return {
        "event_id": row["id"], "timestamp": row["timestamp"].replace(" ", "T") + "Z",
        "actor": {"id": row["actor_user_id"], "type": row["actor_type"], "display_name": actor_name},
        "entity_type": row["entity_type"], "entity_id": row["activity_entity_id"],
        "entity_name": entity_name, "project_name": row["project_name"], "subtask_name": subtask_name,
        "project_id": row["activity_project_id"], "subtask_id": row["activity_subtask_id"],
        "action": "update" if row["action"] in ("move", "status_change") else row["action"],
        "changed_fields": sorted(fields), "values": values, "reason": row["reason"],
    }


def activity_page(db, user, since, until, project_id, types, limit, cursor):
    visible, rights_args = task_visibility_sql(user, subtask=True)
    clauses = ["a.activity_entity_id IS NOT NULL", "a.timestamp >= ?", visible]
    args = [_utc(since, "since"), *rights_args]
    if until is not None:
        end = _utc(until, "until")
        if end <= args[0]:
            raise ApplicationError(400, "until muss nach since liegen", code="invalid_activity_time", field="until")
        clauses.append("a.timestamp < ?")
        args.append(end)
    if project_id is not None:
        clauses.append("a.activity_project_id = ?")
        args.append(project_id)
    if types is not None:
        clauses.append("a.entity_type IN (" + ",".join("?" for _ in types) + ")")
        args.extend(types)
    if cursor is not None:
        # Der Cursor enthält bereits ausgegebene Sortierschlüssel. Keine Abfrage
        # eines möglicherweise fremden Audit-Eintrags anhand einer geratenen ID.
        try:
            stamp, raw_id = cursor.split("/")
            parsed = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
            event_id = int(raw_id)
            if not 0 < event_id < 2**63:
                raise ValueError
        except ValueError:
            raise ApplicationError(400, "Ungültiger Aktivitätscursor", code="invalid_activity_cursor", field="cursor") from None
        clauses.append("(a.timestamp, a.id) < (?, ?)")
        args.extend((parsed.isoformat(sep=" "), event_id))
    rows = db.execute(f"""
        SELECT a.*, t.name AS project_name, st.name AS subtask_name,
               coalesce(nullif(trim(coalesce(u.vorname, '') || ' ' || coalesce(u.nachname, '')), ''), u.username)
                   AS actor_name
        FROM audit_log a
        LEFT JOIN users u ON u.id = a.actor_user_id
        JOIN tasks t ON t.id = a.activity_project_id
        LEFT JOIN sub_tasks st ON st.id = a.activity_subtask_id AND st.project_id = t.id
        WHERE {' AND '.join(clauses)}
        ORDER BY a.timestamp DESC, a.id DESC LIMIT ?
    """, (*args, limit + 1)).fetchall()
    items = [_event(row) for row in rows[:limit]]
    next_cursor = None
    if len(rows) > limit:
        last = items[-1]
        next_cursor = f"{last['timestamp']}/{last['event_id']}"
    return {
        "items": items, "next_cursor": next_cursor,
        "coverage": {
            "source": "audit_log", "scope": "visible_recorded_events",
            "completeness_guaranteed": False,
            "limitations": ["possible_audit_gaps", "unresolved_historical_entries", "deleted_projects_excluded"],
        },
    }
