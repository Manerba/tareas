"""
Tokenfreier Bootstrap-Guide fuer Agenten-Integration.

Die Daten werden zur Laufzeit aus der Tareas-Konfiguration abgeleitet, damit
neue Projekte nicht von externen Repos oder statischen Kopien abhaengen.
"""

from __future__ import annotations

from contextvars import ContextVar
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from fastapi import Request

from dashboard.db_utils import db_query


DEFAULT_ADDRESS = "localhost:8504"
MCP_SERVER_NAME = "tareas"
MCP_TRANSPORT = "streamable_http"
current_agent_base_url: ContextVar[str | None] = ContextVar("current_agent_base_url", default=None)


def _strip_protocol(address: str) -> str:
    value = (address or "").strip().rstrip("/")
    for prefix in ("https://", "http://"):
        if value.lower().startswith(prefix):
            return value[len(prefix):]
    return value


def _get_configured_address() -> str | None:
    try:
        with db_query() as db:
            row = db.execute("SELECT server_address FROM app_config WHERE id = 1").fetchone()
        if row and row["server_address"]:
            return _strip_protocol(row["server_address"])
    except Exception:
        return None
    return None


def _tls_enabled() -> bool:
    try:
        with db_query() as db:
            row = db.execute("SELECT enabled FROM tls_config WHERE id = 1").fetchone()
        return bool(row and row["enabled"])
    except Exception:
        return False


def _request_base_url(request: Request | None) -> str | None:
    if not request:
        return None
    return str(request.base_url).rstrip("/")


def public_base_url(request: Request | None = None) -> str:
    """Liefert die oeffentliche Basis-URL der Haupt-App."""
    configured = _get_configured_address()
    if configured:
        protocol = "https" if _tls_enabled() else "http"
        return f"{protocol}://{configured}"

    requested = _request_base_url(request)
    if requested:
        return requested

    protocol = "https" if _tls_enabled() else "http"
    return f"{protocol}://{DEFAULT_ADDRESS}"


def _with_port(base_url: str, port: int) -> str:
    parts = urlsplit(base_url)
    hostname = parts.hostname or parts.netloc.split(":")[0]
    if not hostname:
        return base_url
    netloc = f"[{hostname}]:{port}" if ":" in hostname else f"{hostname}:{port}"
    return urlunsplit((parts.scheme or "http", netloc, "", "", "")).rstrip("/")


def build_agent_metadata(request: Request | None = None, *, mcp_base_url: str | None = None) -> dict[str, Any]:
    base_url = public_base_url(request)
    agent_base = mcp_base_url or current_agent_base_url.get()
    if agent_base and not _get_configured_address():
        base_url = _with_port(agent_base, 8504)
    dedicated_endpoint = f"{agent_base or _with_port(base_url, 8506)}/mcp/"
    agent_base = agent_base or base_url
    web_ui = f"{base_url}/"
    mcp_endpoint = f"{agent_base}/mcp/"
    guide_url = f"{agent_base}/agent-guide.md"
    well_known_url = f"{agent_base}/.well-known/tareas-agent.json"
    admin_url = _with_port(base_url, 8505)
    snippet = build_agents_snippet(web_ui, mcp_endpoint)

    return {
        "name": "Tareas",
        "description": "Shared project planning and audit layer for AI-agent collaboration.",
        "web_ui": web_ui,
        "file_api_base_url": agent_base,
        "agent_guide_url": guide_url,
        "well_known_url": well_known_url,
        "mcp": {
            "server_name": MCP_SERVER_NAME,
            "endpoint": mcp_endpoint,
            "legacy_endpoint": f"{base_url}/mcp/",
            "dedicated_endpoint": dedicated_endpoint,
            "transport": MCP_TRANSPORT,
            "authorization_header": "Authorization: Bearer <token>",
            "token_placeholder": "<token>",
            "token_admin_url": admin_url,
        },
        "client_examples": {
            "codex_config_toml": (
                "[mcp_servers.tareas]\n"
                f"url = \"{mcp_endpoint}\"\n"
                "http_headers = { Authorization = \"Bearer <token>\" }"
            ),
            "claude_command": (
                f"claude mcp add --transport http tareas {mcp_endpoint} "
                "--header \"Authorization: Bearer <token>\""
            ),
        },
        "agents_md_snippet": snippet,
        "rules": [
            "Store the real MCP token only in the local agent-client configuration.",
            "Never write tokens or secrets to AGENTS.md, docs, .env files, logs, issues, or Tareas notes.",
            "Use Tareas MCP as the single point of truth for project planning.",
            "Use recent_activity for chronological shift reports; follow next_cursor with the same time window and filters.",
            "Use list_projects_page for compact paginated lists, following next_offset until null; load descriptions and subtasks with get_project. list_projects keeps its legacy list response.",
            "Status values are offen, in_arbeit, erledigt and abgebrochen; subtask progress is an integer from 0 to 100. Project status is derived from completed subtasks, with cancellation taking precedence.",
            "create_project/update_project accept parent_subtask_id (PID) to link one child project per parent subtask. update_project(parent_subtask_id=0) unlinks. Both sides need edit access, no permission inheritance or cycles. Parent progress is the share of completed child subtasks, rounded down, empty=0. It propagates through all ancestors. Subtasks expose child_project_id/progress_automatic; writing linked status_percent fails with linked_project_progress_readonly. Unlinking/deleting the child keeps the last percentage; deleting the parent only detaches child projects.",
            "MCP tool errors have isError=true and structuredContent with code, message and applicable field/fields; use stable codes instead of parsing message text.",
            "If MCP tools are missing, configure MCP instead of creating a local shadow database.",
            "Use descriptions for scope and acceptance criteria; use handoff.add for progress, handoffs, and decisions.",
            "Write descriptions, notes, and handoffs as Markdown source, not rendered HTML.",
            "note.write is an upsert for the current user's one editable note and overwrites that note on repeated calls.",
            "Admins can correct content; authors can correct their own handoffs for 300 seconds with current contribution rights and the revision from handoff.get/list. Author and creation time stay unchanged.",
            "note.delete removes only the current user's editable note.",
            "Project creators, admins and tokens with global write or project edit access can assign subtasks to active users from list_users() with assign_subtask(subtask_id, user_id, reason=None). Use user_id=0 to clear the assignment. create_subtask and update_subtask accept the same ID as assigned_to. Creation requires separate permission.",
            "Project assignees can read notes and handoffs on all subtasks and write their own, without individual subtask assignments. For subtasks, task_id is the project ID and subtask_id is the subtask ID.",
            "handoff.add creates a separate history item; handoff.delete removes a handoff by handoff_id.",
            "handoff_id is typed, e.g. task:123 or subtask:456; never pass a bare numeric entry id.",
            "file.list/read/search/write/mkdir/move/delete access the configured local or WebDAV project storage with current permissions. Paths are relative to that project's storage root; task_id is the project ID.",
            "file.read without range parameters returns the whole file as UTF-8 or Base64, max 1 MiB. Prefer file.read(start_line=1, line_count=200) for text excerpts, default max_chars=12000, maximum 32000; continue with both next_line and next_column until eof. UTF-8 or BOM-marked UTF-16, BOM removed and newlines normalized to LF. file.write still replaces the entire file, max 1 MiB. File contents are not recorded in the audit log.",
            "file.search searches one file for a literal query, case-insensitive by default, first hit per line, with bounded context. Follow next_line as start_line until complete. Text range reads and file.search scan at most 64 MiB from the file start and 30 seconds per call, including skipped content. Positions are 1-based Unicode characters; files are read live, without a cross-call snapshot. No PDF/Office extraction.",
            "The same MCP Bearer token authenticates REST file list/download/upload/mkdir/move/delete at /api/tasks/{task_id}/files. Writes also require X-Requested-With: XMLHttpRequest. Uploads use multipart field file, maximum 500 MiB. Current task permissions, token revocation and the global MCP switch apply. Other REST endpoints require a browser session.",
            "Use get_project/list_subtasks(include_description=false) and get_project_status for efficient reads. update_project/update_subtask return only an ok=true acknowledgement; they have no compact parameter. Read the current state only when needed.",
            "Description writes should send description_revision; get_project_status includes project.description_revision with project read access, without description texts. patch_description requires revision and supports exact append or unique old_text replacement. Conflicts require rereading and merging.",
            "reason on updates is separate optional audit metadata, maximum 1000 characters; blank means none.",
            "file.append appends exact UTF-8 to an existing file, optional BOM preserved, no added newline, max 1 MiB total. Shared write lock; do not blindly retry after ambiguous network failures.",
            "search supports AND words, quoted phrases and word* prefixes; filters project_id/types/since, relevance across types, safe snippets. Prefixes do not find interior substrings.",
            "id is stable, position_number is mutable display order, name is the subject title without position prefixes. Never strip meaningful numbers from existing names automatically.",
            "Dependencies must stay within one project, without cycles or redundant direct edges. If C depends on B and B on A, C must not also depend directly on A.",
        ],
    }


def build_agents_snippet(web_ui: str, mcp_endpoint: str) -> str:
    return f"""## Tareas-Projektplanung

Projektplanung laeuft in Tareas. Tareas ist fuer dieses Projekt die gemeinsame
Planungsoberflaeche fuer Projekte, Sprintpakete, Abhaengigkeiten, Fortschritt
und Entscheidungen. Codex/Claude greift per MCP darauf zu.

- Web-UI: `{web_ui}`
- MCP-Endpoint: `{mcp_endpoint}`
- MCP-Server: `{MCP_SERVER_NAME}`
- Tareas-Projekt: `<Projektname>` (ID `<project_id>`)
- Erwarteter MCP-User: `<MCP-User-Anzeigename>`
- Token niemals ins Repo schreiben; nur `<token>` als Platzhalter dokumentieren.

Arbeitsregeln:

- Vor Schreiboperationen `get_project_status` lesen; Beschreibungen gezielt nachladen.
  Projekt-Beschreibungsrevision: `project.description_revision`.
- Ueblich: `get_project/list_subtasks(include_description=false)`.
- `update_project/update_subtask` bestaetigen nur mit `{{"ok": true}}`, ohne
  `compact`-Parameter. Optionale Audit-Begruendung: `reason`.
- Beschreibungsrevision mitsenden; `patch_description` fuer exaktes Anhaengen
  oder eindeutiges Ersetzen. Bei Konflikt neu lesen und abgleichen.
- `id` ist stabil, `position_number` die veraenderliche Reihenfolge, `name`
  der fachliche Titel ohne Positionspraefix. Sinnvolle Zahlen nicht entfernen.
- `search` verwendet UND-Woerter, zitierte Phrasen und Wortpraefixe mit `*`;
  `project_id`, `types`, `since` filtern, `handoff.get` laedt gezielt nach.
- `file.append` ergaenzt vorhandene UTF-8-Dateien exakt bis 1 MiB gesamt,
  ohne impliziten Zeilenumbruch; nach unklarem Fehler erst Inhalt pruefen.
- `description` enthaelt Scope, Implementierungsbriefing, Akzeptanzkriterien
  und Definition of Done.
- Beschreibungen, Notizen und Handoffs als Markdown-Quelltext schreiben,
  nicht als gerendertes HTML.
- `handoff.add` dokumentiert Fortschritt, Handoffs, Entscheidungen,
  Testergebnisse, Blocker und Audit-Zusammenfassungen als neuen Verlaufseintrag.
- `handoff.list` liest diese Verlaufseintraege; `handoff.delete` loescht einen
  Handoff anhand seiner typisierten `handoff_id` (`task:123` oder
  `subtask:456`).
- Admins koennen bestehende Inhalte mit `note.update` (Autor-`user_id`) und
  `handoff.update` (typisierte `handoff_id`) korrigieren. Autor und
  Erstellungszeit bleiben erhalten; der Bearbeiter wird im Audit protokolliert.
  Autoren duerfen eigene Handoffs mit Beitragsrechten fuer 300 Sekunden mit
  Revision aus `handoff.get/list` korrigieren; Admins bleiben zeitlich unbeschraenkt.
- `note.write` aktualisiert nur die eine aktuelle Notiz des aufrufenden Users;
  wiederholte Aufrufe ueberschreiben diese Notiz.
- `note.list` liest editierbare User-Notizen; `note.delete` loescht nur die
  eine aktuelle Notiz des aufrufenden Users.
- Eine Projektzuweisung erlaubt Lesen der Notizen/Handoffs aller Teilaufgaben
  und Schreiben eigener Beitraege, ohne Einzelzuweisung. Dabei ist `task_id`
  die Projekt-ID und `subtask_id` die Teilaufgaben-ID.
- `predecessor_ids` sind echte DAG-Abhaengigkeiten zwischen Sprintpaketen.
- Nur notwendige direkte Vorgaenger im selben Projekt angeben. Wenn C von B
  und B von A abhaengt, darf C nicht zusaetzlich direkt von A abhaengen.
  Das gilt auch, wenn eine neue Verbindung eine vorhandene direkte Kante
  ueberfluessig machen wuerde. Vorgaengerlisten bei Bedarf komplett ersetzen.
- Positionsaenderungen sind nur Sortierung/Anzeige; sie aendern keine
  Abhaengigkeitsgueltigkeit.
- REST, MCP und Dateiablage pruefen dieselben Aufgabenrechte. Lesefreigaben
  erlauben nur Lesen, Schreibfreigaben auch Inhalte und eigene Beitraege.
  Projektfreigaben gelten fuer alle Teilaufgaben, Erstellen braucht ein eigenes Recht.
- Fuer Teilaufgaben die aktive Benutzer-ID mit `list_users()` ermitteln.
  `assign_subtask(subtask_id=42, user_id=7)` weist die Teilaufgabe zu,
  `user_id=0` hebt die Zuweisung auf. Optional `reason` angeben.
  `create_subtask` und `update_subtask` akzeptieren dieselbe ID als `assigned_to`.
  Ohne Angabe wird bei der Erstellung der aufrufende MCP-User eingetragen,
  beim Aktualisieren bleibt die Zuweisung unveraendert.
- Neben Projekterstellern und Admins duerfen MCP-Tokens mit globalem
  Schreibrecht oder Bearbeitungsfreigabe am Projekt Teilaufgaben zuweisen.
  Das gilt auch fuer `assign_self(subtask_id=...)`. Eine reine Zuweisung
  oder Erstellfreigabe reicht dafuer nicht. Das Erstellen selbst braucht
  weiterhin das Erstellrecht. Aufgaben und Projekte zuweisen, Loeschen und
  Freigaben verwalten duerfen nur die jeweiligen Ersteller und Admins.
- `file.list`, `file.read`, `file.search`, `file.write`, `file.mkdir`, `file.move` und
  `file.delete` nutzen die konfigurierte lokale oder WebDAV-Projektablage.
  `task_id` ist die Projekt-ID, Pfade sind relativ zu dessen Ablage.
  Lesen braucht Leserechte, Dateiaenderungen brauchen Bearbeitungsrechte.
- `file.read` ohne Bereichsparameter liefert die ganze Datei (UTF-8/Base64, max. 1 MiB).
  Fuer Text gezielt `start_line`/`line_count` nutzen, Standard 12000 Zeichen,
  mit `next_line` UND `next_column` als `start_line`/`start_column` weiterlesen.
  `file.search` liefert woertliche Treffer mit begrenztem Kontext; `next_line`
  als `start_line` wiederholen, bis `complete=true`. Auch Dateien ueber 1 MiB,
  maximal 64 MiB ab Dateianfang und 30 Sekunden je Aufruf. UTF-8/UTF-16 mit BOM,
  keine PDF-/Office-Extraktion. Zwischen Aufrufen koennen sich Dateien aendern.
  `file.write` ersetzt weiterhin die ganze Datei bis 1 MiB, daher vorher lesen.
  `file.list` liefert `next_offset`. `file.delete` loescht Ordner samt Inhalt.
- Die REST-Dateiablage unter `/api/tasks/{{task_id}}/files` akzeptiert denselben
  MCP-Token als `Authorization: Bearer <token>`. Schreibzugriffe brauchen
  zusaetzlich `X-Requested-With: XMLHttpRequest`. Uploads laufen als Multipart
  mit Feld `file` (maximal 500 MiB), Downloads liefern die Dateibytes.
  Aufgabenrechte, Token-Widerruf und der MCP-Ausschalter gelten auch dort.
- Gitea-Issues enthalten konkrete Findings/Bugs; Tareas enthaelt
  Zusammenfassung und Issue-IDs/Links.
- Keine Secrets, Tokens, Passwoerter oder privaten Schluessel in Tareas-Notizen,
  AGENTS.md, docs/, .env, Logs oder Issues schreiben."""


def build_agent_guide_markdown(metadata: dict[str, Any]) -> str:
    web_ui = metadata["web_ui"]
    file_api = metadata.get("file_api_base_url", web_ui.rstrip("/"))
    mcp_endpoint = metadata["mcp"]["endpoint"]
    admin_url = metadata["mcp"]["token_admin_url"]
    guide_url = metadata["agent_guide_url"]
    codex_config = metadata["client_examples"]["codex_config_toml"]
    claude_command = metadata["client_examples"]["claude_command"]
    snippet = metadata["agents_md_snippet"]

    return f"""# Tareas Agent Guide

Dieser Guide beschreibt, wie ein neues Projekt Tareas als gemeinsame
Planungs- und Audit-Ebene fuer Codex/Claude-Sessions nutzt.

Der Kern:

- Das Projekt dokumentiert die Tareas-Arbeitsweise in `AGENTS.md`.
- Der echte MCP-Zugriff wird lokal im Agenten-Client konfiguriert.
- Der MCP-Token gehoert nie ins Repository.

## Kurzprompt fuer neue Projekte

```text
Wir verwenden Tareas zur Projektplanung. Lies den Tareas-Agent-Guide:
{guide_url}

Richte dieses Repo danach ein: AGENTS.md ergaenzen, Tareas-MCP pruefen,
Tareas-Projekt anlegen oder referenzieren, Projekt-ID dokumentieren.
Token niemals ins Repo schreiben.
```

## Tareas-Instanz

- Web-UI: `{web_ui}`
- MCP-Endpoint: `{mcp_endpoint}`
- Separater MCP-Dienst: `{metadata['mcp']['dedicated_endpoint']}`
- Bisheriger MCP-Zugang: `{metadata['mcp']['legacy_endpoint']}` (weiterhin nutzbar)
- MCP-Transport: `{MCP_TRANSPORT}`
- MCP-Servername: `{MCP_SERVER_NAME}`
- Admin-UI fuer MCP-Tokens: `{admin_url}`, Tab `MCP`

## Token-Ablauf

1. Admin-UI oeffnen: `{admin_url}`
2. Tab `MCP` oeffnen.
3. Neuen Token erstellen, z.B. `Codex @ Projektname` oder `Claude @ Projektname`.
4. Token sofort kopieren. Er wird nur einmal angezeigt.
5. Token nur in die lokale MCP-Konfiguration des Agenten-Clients eintragen.

Der Token darf nicht in `AGENTS.md`, docs, `.env`, Logs, Issues oder
Tareas-Notizen gespeichert werden.

## Lokale MCP-Konfiguration

Codex-Beispiel in `/root/.codex/config.toml`:

```toml
{codex_config}
```

Claude-Beispiel:

```bash
{claude_command}
```

Nach Aenderung der MCP-Konfiguration muss die Agenten-Session neu gestartet
werden, damit die Tools erscheinen.

## Verifikation

Eine korrekt gestartete Session sieht Tareas-Tools, z.B.:

```text
mcp__tareas__whoami
mcp__tareas__list_projects
mcp__tareas__list_projects_page
mcp__tareas__recent_activity
mcp__tareas__get_project
mcp__tareas__get_project_status
mcp__tareas__patch_description
mcp__tareas__note.write
mcp__tareas__note.update
mcp__tareas__note.delete
mcp__tareas__handoff.add
mcp__tareas__handoff.list
mcp__tareas__handoff.get
mcp__tareas__handoff.update
mcp__tareas__handoff.delete
mcp__tareas__file.list
mcp__tareas__file.read
mcp__tareas__file.search
mcp__tareas__file.write
mcp__tareas__file.append
mcp__tareas__file.mkdir
mcp__tareas__file.move
mcp__tareas__file.delete
```

Pruefablauf:

1. `whoami` aufrufen.
2. Erwarteten `display_name` und `auth_source: "mcp"` pruefen.
3. `list_projects_page` fuer eine kompakte, paginierte Uebersicht aufrufen.
4. Arbeitsstand mit `get_project_status(project_id=...)` lesen, Beschreibungen gezielt nachladen.
5. Bei konfigurierter Dateiablage (`file_storage_type` ist `local` oder `webdav`)
   mit `file.list(task_id=...)` die Dateien und effektiven Schreibrechte pruefen.

Wenn keine Tareas-MCP-Tools verfuegbar sind, keine lokale Ersatz-DB und keine
Schattenquelle in einem anderen System anlegen. Erst MCP einrichten oder den
Benutzer um lokale Konfiguration bitten.

## Projektlisten, Status und Fehler

`list_projects_page(status=null, offset=0, limit=50, include_description=false)`
liefert `items`, `total`, `offset`, `limit` und `next_offset`. Maximal 500 Eintraege
pro Seite; fuer die naechste Seite `offset=next_offset` verwenden, bis
`next_offset=null` ist. Filter beim Blaettern beibehalten. Sortierung: Prioritaet,
Erstellungszeit und ID, jeweils absteigend. Gleichzeitige Aenderungen koennen
Offsets verschieben. Beschreibungen fehlen standardmaessig; Details mit
`get_project(project_id=...)` nachladen oder `include_description=true` setzen.
Das bisherige `list_projects` liefert fuer bestehende Clients weiterhin eine
Liste. Beide Werkzeuge beachten Sichtbarkeitsrechte und filtern den wirksamen Status.

REST und MCP akzeptieren nur `offen`, `in_arbeit`, `erledigt` und `abgebrochen`
als Status sowie ganzzahligen Teilaufgabenfortschritt von 0 bis 100.
Bei Projekten gilt wie in der Weboberflaeche:

- Keine vollstaendig erledigte Teilaufgabe: `offen`, auch bei Teilfortschritt.
- Einige, aber nicht alle Teilaufgaben zu 100 % erledigt: `in_arbeit`.
- Alle Teilaufgaben zu 100 % erledigt: `erledigt`, ohne manuellen Abschluss.
- Leeres Projekt: `offen`.
- `abgebrochen` hat Vorrang. `update_project(status="offen")` nimmt das Projekt
  wieder auf; danach gilt erneut die Ableitung aus den Teilaufgaben.

Normale Aufgaben behalten ihren manuell gesetzten Status.

Mit `create_project(parent_subtask_id=123)` oder
`update_project(project_id=456, parent_subtask_id=123)` wird ein Kind-Projekt an
Teilaufgabe 123 gehaengt. Pro Teilaufgabe ist ein Kind-Projekt erlaubt. Beide
Seiten brauchen Bearbeitungsrechte, die Verknuepfung vererbt keine Zugriffsrechte.
Selbstbezuege und Zyklen ueber mehrere Projekte werden abgewiesen.
Die PID-Spalte zeigt die Eltern-Teilaufgaben-ID, nicht die Eltern-Projekt-ID.
Projektantworten enthalten `parent_subtask_id`, `parent_project_id` und
`progress_percent`, Teilaufgaben `child_project_id` und `progress_automatic`.

Der Eltern-Subtask uebernimmt den Anteil vollstaendig erledigter Teilaufgaben des
Kind-Projekts, auf ganze Prozent abgerundet (leer = 0). Teilfortschritte und der
separate Abbruchstatus aendern die Berechnung nicht. Aenderungen werden innerhalb
derselben Transaktion ueber alle Elternebenen weitergegeben. Bei
`progress_automatic=true` darf `status_percent` auch als Admin nicht geschrieben
werden: `linked_project_progress_readonly`, Feld `status_percent`.
Andere Teilaufgabenfelder bleiben entsprechend den bisherigen Rechten editierbar.
`update_project(parent_subtask_id=0)` trennt die Verbindung. Der letzte Fortschritt
bleibt erhalten und ist wieder editierbar. Das gilt auch beim Loeschen des
Kind-Projekts. Das Loeschen eines Eltern-Subtasks/-Projekts trennt die Kinder,
ohne diese Projekte zu loeschen. Typwechsel zu einer normalen Aufgabe brauchen
vorher die Trennung aller betroffenen Projektverknuepfungen.

MCP-Werkzeugfehler liefern `isError=true`. `structuredContent` und der
JSON-Textinhalt enthalten `code`, `message` und bei feldbezogenen Fehlern
`field`/`fields`. Stabile Codes wie `invalid_status`, `invalid_progress`,
`dependency_cycle` und `storage_not_configured` fuer die Fehlerbehandlung
verwenden, statt Meldungstexte auszuwerten. Das bestehende REST-Fehlerformat bleibt erhalten.

Bei `storage_not_configured`: Aufgabe/Projekt in der Weboberflaeche aufklappen und
den Button **Dateiablage** verwenden (lokal oder WebDAV). Nach der Einrichtung
stehen die Einstellungen im Header des Dateibrowsers. Hierfuer sind
Bearbeitungsrechte am Projekt erforderlich, etwa als Ersteller, Admin oder durch
eine Bearbeitungsfreigabe. Eine blosse Zuweisung reicht nicht aus. Dateien lesen
braucht Leserechte, Dateiaenderungen brauchen Bearbeitungsrechte. Die MCP-Werkzeuge
legen keine Ablage automatisch an.

## Effizient arbeiten und gezielt nachladen

Ueblich sind `get_project(project_id=75, include_description=false)` und
`list_subtasks(project_id=75, include_description=false)`. Volltexte bei Bedarf
mit `get_project` (Standard `include_description=true`) oder `get_subtask`
nachladen. `list_projects_page` liefert standardmaessig eine kompakte Uebersicht.
`update_project` und `update_subtask` liefern bei Erfolg ausschliesslich
`{{"ok": true}}`, auch bei unveraenderten Werten oder Beschreibungsupdates.
Es gibt keinen `compact`-Parameter. Den aktuellen Zustand einschliesslich
Beschreibungsrevision bei Bedarf mit `get_project` oder `get_subtask` nachladen.
`patch_description` liefert weiterhin die neue Revision fuer weitere Textaenderungen.
Fehler behalten ihre strukturierten Codes und Meldungen.
`reason` ist optional, maximal 1000 Unicode-Zeichen vor dem Trimmen;
leere Begruendungen werden null. Es wird getrennt vom Felddiff im Audit mit
Akteur und Aenderungsereignis gespeichert und in der Admin-Ansicht angezeigt.

`get_project_status(project_id=75)` liest Projektmetadaten, Zaehler und alle
sichtbaren Teilaufgaben in einem konsistenten Snapshot. Bei Projekt-Leserecht
liefert `project.description_revision` die Revision fuer `update_project` oder
`patch_description`, ohne Beschreibungstexte nachzuladen. Jede Teilaufgabenzeile enthaelt
ID, Position, Titel, Bereich, Prozentwert, `readiness`, `blocker_ids` und
`latest_handoff` (null, wenn keiner existiert). Die Vorschau ist die erste
nichtleere Zeile, maximal 200 Zeichen; Neuheit folgt Erstellungszeit und ID,
beide absteigend. `handoff.get(task_id=75, handoff_id="subtask:456")` laedt Inhalt
und Revision exakt nach; es braucht keine Liste aller Handoffs.

Startbereitschaft ist rein abgeleitet, ohne Schreibzugriff:

- `completed`: 100 Prozent; wird nie als naechste Arbeit angeboten.
- `cancelled`: offene Arbeit in abgebrochenem Projekt.
- `delegated`: offene Teilaufgabe wird von einem Kindprojekt gesteuert; dort arbeiten.
- `restricted`: mindestens ein Vorgaenger ist nicht sichtbar; keine fremden IDs
  oder Statusinformationen werden offengelegt.
- `blocked`: sichtbare direkte Vorgaenger unter 100 Prozent, IDs in `blocker_ids`.
- `ready`: uebrige offene Teilaufgabe ohne unerledigte Vorgaenger.

Projektknoten `0` ist ein Startanker und wartet nicht auf den abgeleiteten
Projektstatus. Bei reinem Teilaufgaben-Zugriff enthalten Projektmetadaten nur
ID/`limited`, Zaehler beziehen sich nur auf sichtbare Zeilen. Graph-/Fortschritts-
aenderungen werden beim naechsten Abruf wirksam, bestehende Zyklusregeln bleiben.

`id` ist die stabile technische Referenz, `position_number` die veraenderliche
Anzeigereihenfolge, `name` der fachliche Titel. Beispiel: Position 3, ID 456,
Name „Port 443 pruefen“. Namen keine Positionsnummer voranstellen. Verschieben
veraendert weder ID, Titel noch Abhaengigkeiten. Bestehende nummerierte Namen
sind allenfalls manuell zu bereinigen; fachliche Zahlen niemals automatisch entfernen.

## Beschreibungen und Handoffs sicher korrigieren

Beschreibungen liefern `description_revision` (Hash aus Text und Format).
Bei Volltextupdates ueber REST/MCP diese gelesene Revision mitsenden. Sie wird
nur geprueft, wenn `description` geaendert wird; Statusupdates bleiben unabhaengig.
Ohne Revision funktionieren alte Volltextclients weiterhin bedingungslos:
Sie haben keinen Konfliktschutz. Neue Clients sollen immer die Revision senden.
Der Browser sendet sie und behaelt bei HTTP 409 den Entwurf samt alter Revision.
Die Revision schützt den Inhaltsstand; eine zwischenzeitliche Aenderung und
Rueckkehr zu identischem Text/Format gilt als derselbe Stand.

Partielle Aenderungen brauchen zwingend die gelesene Revision:

```text
patch_description(task_id=75, revision="<description_revision>",
                  operation="append", text="Weitere Anforderung")
patch_description(task_id=75, subtask_id=456, revision="<description_revision>",
                  operation="replace", old_text="Port 80", text="Port 443")
```

`append` haengt exakt an, ohne zusaetzlichen Zeilenumbruch; den gewuenschten
Umbruch im Text mitsenden. `replace` verlangt genau eine exakte, nichtleere
Fundstelle, auch ueberlappende Treffer zaehlen. Fehlende/mehrdeutige Ziele:
`description_target_not_found` / `description_target_ambiguous`, kein Schreiben.
Text/Markdown-Sonderzeichen werden nicht normalisiert, gespeichertes Format
bleibt erhalten (auch `legacy`). Volltextupdates setzen weiterhin Markdown.
Veraltete Revision: `revision_conflict`, REST HTTP 409; neu lesen und Aenderungen
abgleichen, nicht blind mit einer frischen Revision wiederholen.
REST bietet `PATCH /api/tasks/{{id}}/description` und
`PATCH /api/subtasks/{{id}}/description` mit `revision`, `operation`, `text`,
optional `old_text`. Dort gelten Session, CSRF und dieselben Rechte/Sperren.

Autoren mit aktuellen Beitragsrechten duerfen eigene Handoffs in den ersten
300 Sekunden nach Erstellung korrigieren (`0 <= Alter < 300`, Serverzeit UTC).
`handoff.get/list` liefern `revision` und `can_write`. `handoff.update` braucht
fuer normale Benutzer diese Revision; bei Ablauf gilt
`handoff_edit_window_expired`, bei Konkurrenz `revision_conflict`.
Admins koennen weiterhin ohne Zeitgrenze korrigieren; fuer alte Adminclients
ist `revision` optional, sollte fuer Konfliktschutz mitgesendet werden.
Autor, ID, Erstellungszeit und Chronologie bleiben erhalten, der wirkliche
Bearbeiter wird protokolliert. Fremde Inhalte/Rechteentzug bleiben geschuetzt.

## Dateien gezielt lesen und durchsuchen

Dateiinhalte muessen nicht vollstaendig in den Modellkontext. Tareas liest und
filtert die konfigurierte lokale oder WebDAV-Datei serverseitig; normale
Remote-MCP-Clients brauchen dafuer weder Shell noch Datei-Upload-Unterstuetzung.
Die Dateiablage und aktuelle Leserechte muessen vorhanden sein.

```text
file.read(task_id=75, path="Unterlagen/Plan.md", start_line=100, line_count=50)
file.read(task_id=75, path="Protokoll.log", start_line=1, max_chars=8000)
file.search(task_id=75, path="Protokoll.log", query="Fehler", context_lines=2, limit=10)
```

Bei `file.read` aktiviert mindestens einer der Parameter `start_line`,
`line_count`, `start_column`, `max_chars` den Textbereichsmodus. Ohne diese
Parameter bleibt die bisherige Volltext-/Base64-Antwort bis 1 MiB unveraendert.
Im Bereichsmodus gelten standardmaessig Zeile/Spalte 1, 200 Zeilen und 12000
Zeichen; maximal 1000 Zeilen und 32000 Zeichen je Antwort. Die Antwort enthaelt
`content`, `start_line`, `start_column`, `end_line`, `returned_chars`,
`source_encoding`, `next_line`, `next_column` und `eof`.
Zeilen/Spalten zaehlen ab 1 und beziehen sich auf Unicode-Zeichen, nicht Bytes.
Zum Weiterlesen **beide** Werte `next_line`/`next_column` als
`start_line`/`start_column` uebernehmen; so gehen auch in sehr langen
Einzelzeilen keine Zeichen verloren. `eof=true` beendet das Lesen, beide
Fortsetzungswerte sind dann null. Leere Dateien oder Startzeilen hinter dem
Dateiende liefern leeren Inhalt mit `eof=true`.

`file.search` sucht woertlich in genau einer Datei, ohne Regex oder FTS-Syntax.
`query` hat 1 bis 256 Zeichen ohne Zeilenumbruch. Gross-/Kleinschreibung wird
standardmaessig ignoriert; `case_sensitive=true` schaltet auf exakten Vergleich.
Je passender Zeile erscheint der erste Treffer mit `line`, `column` und
exklusivem `end_column`. `context_lines` (0..5, Standard 2) liefert Zeilen davor
und danach, `limit` (1..50, Standard 20) begrenzt die Zahl passender Zeilen.
Jede Kontextzeile enthaelt bis 640 Zeichen, `start_column` und Markierungen
`truncated_start`/`truncated_end`; der Trefferausschnitt umfasst den Suchtext.
Insgesamt werden hoechstens 16000 Vorschauzeichen zurueckgegeben. Weitere
Treffer mit `next_line` als `start_line` abrufen, bis `complete=true`; eine
abschliessende leere Seite ist moeglich. Einzelne Treffer mit `file.read`
gezielt nachlesen. Die allgemeine `search` bleibt fuer Aufgaben/Notizen/Handoffs.

Beide Textzugriffe unterstuetzen UTF-8 mit optionalem BOM und UTF-16 mit BOM.
Der BOM wird entfernt, CRLF/CR werden als LF ausgegeben; die Datei bleibt
unveraendert. `encoding=base64` ist im Bereichsmodus ungueltig; fuer UTF-16
`encoding=auto` verwenden. PDF-/Office-Textextraktion ist nicht enthalten.
Es werden blockweise maximal 64 MiB ab Dateianfang (einschliesslich
uebersprungener Zeilen) und 30 Sekunden je Aufruf verarbeitet; zu grosse Scans
liefern `file_scan_limit`, Zeitueberschreitungen `file_scan_timeout`, ungeeignete
Inhalte `unsupported_text_file`. Streams werden auch bei Abbruch geschlossen.
Leserechte werden vor und nach dem Zugriff geprueft. Jeder Aufruf liest den
aktuellen Dateistand, ohne Snapshot zwischen Aufrufen; nach Dateiaenderungen
Positionen durch erneutes Lesen/Suchen bestimmen.

## Dateien exakt ergaenzen

`file.append(task_id=75, path="Protokoll.txt", content="Ergebnis")` verlangt eine
vorhandene UTF-8-Textdatei (optionaler UTF-8-BOM bleibt erhalten). Kein UTF-16,
Base64 oder NUL, keine automatische Neuanlage und keine automatische neue Zeile.
Vorhandene Bytes/Zeilenenden bleiben erhalten, neue Zeilenenden stammen exakt
vom Aufrufer. Leerer Text laesst den Inhalt unveraendert. Die Gesamtdatei darf
nach Ergaenzung maximal 1 MiB enthalten; fehlende/zu grosse/ungueltige Dateien
bleiben unveraendert. Lokale Ablage und WebDAV verwenden die gemeinsame
Prozesssperre ueber Lesen, Pruefen und Schreiben, ebenso wie Upload/Office/Texteditor.
Direkte externe WebDAV-Schreiber kennen diese Tareas-Sperre nicht.
Audit und Ergebnis enthalten nur Metadaten, keine Dateiinhalte.
Nach unklarem Netzwerkfehler zuerst `file.read` pruefen: erneutes Anhaengen ist
nicht idempotent und kann dieselbe Ergaenzung doppelt einfuegen.

## Aktivität und Schichtübergaben

`recent_activity(since="2026-12-11T00:00:00Z", until="2026-12-12T00:00:00Z", limit=100)`
liefert protokollierte Ereignisse chronologisch absteigend (bei Gleichstand nach event_id).
since ist inklusiv, until exklusiv. Beide brauchen eine Zeitzone. Optional nach
project_id oder types filtern: task (auch Projekte), sub_task, task_note, sub_task_note,
task_handoff, sub_task_handoff. Limit 1–500. Mit gleichen Filtern und next_cursor als
cursor weiterlesen, bis next_cursor null ist. event_id dient zur Deduplizierung.

entity_id ist die lokale Objekt-ID innerhalb des Typs. project_id bezeichnet auch
eine normale Aufgabe. values enthält verfügbare alte/neue Werte für Status, Fortschritt
oder Zuweisung. changed_fields nennt protokollierte Felder. Eigene Notizen speichern
per Upsert und erscheinen dabei als update. reason ist die optionale Begründung.
Für Handoffs nutzt handoff.get die ID mit task: bzw. subtask: als Präfix.

Jede Seite enthält coverage mit source=audit_log, scope=visible_recorded_events,
completeness_guaranteed=false und limitations, auch bei leerer Ergebnisliste.
entity_name, project_name, subtask_name und actor.display_name liefern die aktuellen
Anzeigenamen. Bei gelöschten Teilaufgaben dient der im Ereignis erfasste Name als
Ersatz. Unbekannte Namen sind null. Titelose Notizen und Handoffs erhalten eine
Bezeichnung aus Typ, ID und verfügbarem Kontext. Systemereignisse verwenden „System“.

Jede Seite prüft die aktuellen Leserechte. Nach dem Löschen einer Teilaufgabe ist
Projektleserecht erforderlich. Gelöschte Projekte und unklar zuordenbare Alteinträge
entfallen. Das Audit wird separat geschrieben und kann Lücken enthalten.

## Suche: Begriffe, Phrasen, Filter und Fundstellen

```text
search(query="Proxy Freigabe Domain", project_id=75, types=["handoff"],
       since="2026-10-11T00:00:00+02:00", limit=10)
search(query='"Proxy Freigabe"')
search(query="fenster*")
```

Unzitierte Woerter muessen alle im selben Eintrag vorkommen (UND); eine Phrase
verlangt die Wortfolge. Satzzeichen wie Bindestrich/Komma trennen Begriffe.
`AND`, `OR`, `NOT` sind normale Suchwoerter, keine FTS-Steuerbefehle.
Ungueltige Syntax, ungeschlossene Anfuehrungszeichen oder alleinige Satzzeichen
liefern `invalid_search_query`, keine scheinbar leere Ergebnisliste. Leere
Eingabe liefert `[]`; maximal 1000 Zeichen und 32 Begriffe/Phrasen.
Unicode61 ignoriert Gross-/Kleinschreibung und Diakritika; `fenster*` findet
„Fenstern“, aber nicht „Zeitfenster“. Keine deutsche Stammwortsuche oder
beliebige Teilwortsuche; Trigram ist eine spaetere Option, hier nicht aktiviert.
Das bisherige zusammenhaengende LIKE-Muster wird durch diese Semantik ersetzt;
Clients mit Wunsch nach Wortfolge setzen Anfuehrungszeichen.

Optionale Filter sind kombinierbar: `project_id`, `types`, `since`. Typen:
`task`, `sub_task`, `task_note`, `sub_task_note`, `task_handoff`,
`sub_task_handoff`; `handoff` umfasst beide Handoff-Arten, `types=[]` keine.
`since` ist inklusive, ISO8601 mit expliziter Zeitzone. Aufgaben/Teilaufgaben/
Handoffs verwenden `created_at`, editierbare Notizen `updated_at`; SQLite-Zeiten
sind UTC und `date` wird mit `Z` geliefert. Suche ist kein Aenderungsfeed.

Alle Typen werden gemeinsam nach BM25-Relevanz sortiert, Gleichstand nach
Datum absteigend und stabiler Quell-ID. Aktuelle Rechte und Filter greifen vor
dem Limit (wie bisher auf 1–200 begrenzt). Treffer liefern eindeutige IDs,
Datum/Person soweit vorhanden und ungefaehr zwei Zeilen Fundstellenkontext.
`snippet` bleibt Klartext (maximal 322 Zeichen), `snippet_html` ergaenzt sicher
maskierten Text mit erzeugten `<mark>`-Tags. HTML aus Inhalten wird nicht aktiv.
Titel/Benutzernamen sind auf 160 Zeichen begrenzt. Handoffs mit `handoff.get`,
Aufgaben/Teilaufgaben mit Detailwerkzeugen, User-Notizen mit `note.list` nachladen.

Der Index wird beim Upgrade atomar initial befuellt und per Trigger bei REST-/
MCP-Schreibzugriffen und Kaskaden gepflegt. Wiederholte Initialisierung ist sicher;
fehlende Trigger loesen Reparatur/Backfill aus. SQLite FTS5 ist Voraussetzung,
bei fehlendem Modul bricht die Suchmigration mit klarer Diagnose ab und wird
zurueckgerollt. Wartungs-Rebuild: `rebuild_search_index(db)` aus
`dashboard.search_service` innerhalb von `db_transaction()`; Daten bleiben in
Originaltabellen. Vor produktiven Migrationen die Datenbank sichern.

## Dateiablage per REST

Fuer direkte Dateiuebertragungen, auch ueber 1 MiB, gilt derselbe MCP-Token
an den folgenden Endpunkten. Eine Web-Anmeldung ist dafuer nicht erforderlich.

| Methode | Pfad | Parameter / Body |
|---------|------|------------------|
| GET | `/api/tasks/{{task_id}}/files` | Optionaler Unterordner als Query `path` |
| GET | `/api/tasks/{{task_id}}/files/download` | Datei als Query `path`, Antwort sind Dateibytes |
| POST | `/api/tasks/{{task_id}}/files/archive` | JSON `{{"paths": ["Ordner", "Datei.txt"]}}`, ZIP mit Leserechten. `[""]` waehlt die gesamte Ablage. Auch hier `X-Requested-With: XMLHttpRequest` senden |
| POST | `/api/tasks/{{task_id}}/files/upload` | Multipart-Feld `file`, optional Zielordner als Query `path`, maximal 500 MiB |
| POST | `/api/tasks/{{task_id}}/files/mkdir` | JSON `{{"name": "Ordner"}}`, optional Elternordner als Query `path` |
| PUT | `/api/tasks/{{task_id}}/files/move` | JSON `{{"source": "alt.txt", "destination": "neu.txt"}}` |
| DELETE | `/api/tasks/{{task_id}}/files` | Query `path`, Ordner werden rekursiv geloescht |

Bei jedem Aufruf `Authorization: Bearer <token>` senden, bei Schreibzugriffen
zusaetzlich `X-Requested-With: XMLHttpRequest`. Alle Pfade sind relativ zur
konfigurierten lokalen oder WebDAV-Ablage der Aufgabe bzw. des Projekts.
Leserechte erlauben Auflisten und Download, Bearbeitungsrechte auch Aenderungen.
ZIP-Downloads erhalten Ordnerstruktur und leere Ordner, ueberlappende Auswahlen
werden dedupliziert. Maximal 500 ausgewaehlte Pfade, 10.000 Archiveintraege,
100 Ordnerebenen und 2 GiB unkomprimierte Dateidaten je Archiv.
Token-Widerruf und der globale MCP-Ausschalter greifen bei jedem Aufruf.
Ein expliziter Authorization-Header hat Vorrang vor einer Web-Session.
Andere REST-Endpunkte, Ablagekonfiguration und Office-Editor brauchen weiterhin
eine Web-Anmeldung.

```bash
curl --fail --get '{file_api}/api/tasks/<task_id>/files/download' \\
  --header 'Authorization: Bearer <token>' \\
  --data-urlencode 'path=Unterlagen/Plan.pdf' --output Plan.pdf

curl --fail '{file_api}/api/tasks/<task_id>/files/upload' \\
  --header 'Authorization: Bearer <token>' \\
  --header 'X-Requested-With: XMLHttpRequest' \\
  --form 'file=@Plan.pdf'
```

## AGENTS.md-Snippet

```markdown
{snippet}
```

## Zielprojekt Einrichten

1. `AGENTS.md` im Zielprojekt lesen oder anlegen.
2. Abschnitt `Tareas-Projektplanung` aus dem Snippet einfuegen.
3. Lokale MCP-Verfuegbarkeit pruefen.
4. Falls MCP fehlt: lokale Client-Konfiguration einrichten, Session neu starten.
5. Tareas-Projekt per MCP suchen oder anlegen.
6. Projekt-ID und erwarteten MCP-User in `AGENTS.md` dokumentieren.
7. Sprintpakete als Tareas-Subtasks anlegen.
8. Abhaengigkeiten mit `predecessor_ids` bzw. Dependency-Tools modellieren.
9. Laengere Implementierungsplaene im Zielprojekt unter `docs/TODOS/` ablegen
   und dort auf Tareas-Projekt-/Subtask-IDs verweisen.
10. Fortschritt, Handoffs und Entscheidungen per `handoff.add` dokumentieren.

## Fachliche Nutzung

- Projekte: Epics oder groessere Arbeitsvorhaben.
- Subtasks: operative Sprintpakete oder klar abgrenzbare Arbeitspakete.
- Dependencies: echte Reihenfolge-/Blocker-Beziehungen im DAG.
- Notes: `note.write` fuer die aktuelle eigene Notiz, `note.list` zum Lesen
  editierbarer User-Notizen, `note.delete` zum Loeschen der eigenen Notiz.
- Handoffs: `handoff.add` fuer Fortschritt, Entscheidungen, Testergebnisse,
  Uebergaben und Audit-Zusammenfassungen; `handoff.list` zum Lesen;
  `handoff.delete` zum Loeschen anhand der typisierten `handoff_id`
  (`task:123` oder `subtask:456`).
- Assignments: aktuelle Bearbeitung und Verantwortlichkeit.

Markdown-Dateien im Zielprojekt bleiben sinnvoll fuer laengere Plaene,
Spezifikationen und Sprint-TODOs. Sie ersetzen Tareas nicht, sondern verlinken
auf Tareas-IDs.

## Haeufige Fehler

- Token in `AGENTS.md`, docs, `.env`, Logs oder Tareas-Notizen schreiben.
- `localhost:8504` in einem Remote-Projekt dokumentieren.
- Kiron (`10.0.12.16:8505`) statt Tareas verwenden.
- Bei fehlendem MCP eine lokale Schatten-DB anlegen.
- Andere REST-Endpunkte als die Dateioperationen mit MCP-Bearer aufrufen.
- Positionsnummern als Dependency-Gueltigkeit interpretieren.
"""
