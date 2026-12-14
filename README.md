# Tareas

A self-hosted task and project management tool built with **FastAPI** and **Vanilla JavaScript**. Tareas is optimized for collaboration with AI agents: agents can work with projects, subtasks, notes, dependencies, and assignments through the built-in MCP server while all write actions stay attributable and auditable.

## Features

- **Task & Project Management** - Create tasks, organize them into projects with subtasks, dependencies, and deadlines
- **Cancellation** - Keep cancelled tasks and projects with their content, filter by status, and resume them when needed
- **Interactive Network Diagram** - Visualize project dependencies as an interactive graph (vis-network)
- **Sharing & Permissions** - Creators and administrators share tasks and projects through Settings → Permissions. Read or edit access is separate from assignment; projects also offer permission to create subtasks. Changes are saved together or discarded with Cancel. Admins can edit all projects, tasks, notes and handoffs regardless of ownership.
- **Markdown Descriptions & Notes** - Formatted reading view with source editing, lists, tables, and code blocks. Project and subtask descriptions can pop out into a separate window with unsaved edits retained.
- **Handoffs** - Add Markdown handoffs to tasks, projects and subtasks directly in the UI or through MCP. Contributors see an Add handoff button in the history; saved entries appear immediately with their author and timestamp. Authors can correct their own handoffs for five minutes.
- **File Storage** - Dedicated local storage per task/project or a Nextcloud/WebDAV directory, with tree view, drag & drop upload and context menus
- **Text File Editor** - Preview and edit Markdown, text and scripts in a dialog, with a pop-out window that retains unsaved edits
- **ONLYOFFICE Integration** - Edit Office documents (docx, xlsx, pptx) directly in the browser via WOPI
- **LDAP/Active Directory** - Authenticate users against AD, automatic sync, group-based access
- **Email Notifications** - SMTP integration with configurable templates for assignments, status changes, deadlines
- **AI Agent Collaboration** - Built-in MCP server for project/task automation by AI agents with token-based access
- **TLS Support** - Optional HTTPS with certificate management via Admin UI
- **Admin Panel** - Separate admin interface (Port 8505) for user management, LDAP, Nextcloud, ONLYOFFICE, mail, TLS, and MCP configuration
- **Light/Dark Theme** - CSS Custom Properties with persistent preference
- **APT Package** - Install via `.deb` package on Ubuntu/Debian

## Screenshots

**Project view** — Rich text description, Nextcloud file browser, inline editing
![Project View](docs/Screenshot-Projekt.png)

**Subtask list** — Dependencies, status tracking, priority, assignments
![Subtask List](docs/Screenshot-Projekt2.png)

**Network diagram** — Interactive dependency graph with auto-layout and status colors
![Network Diagram](docs/Screenshot-Netplan.png)

## Installation

### Option 1: APT Package (Recommended)

```bash
curl -s https://your-repo-server/tareas/install.sh | bash
```

This sets up the APT repository and installs Tareas with all dependencies.

### Option 2: Manual Installation

```bash
# Clone the repository
git clone https://github.com/Manerba/tareas.git
cd tareas

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Start the application
python dashboard/app.py
```

The dashboard is available at `http://localhost:8504`.

> **Note:** Tested on Ubuntu 24.04 Server (standard installation).

### Option 3: Systemd Service

After manual installation, copy the service files:

```bash
cp scripts/tareas.service /etc/systemd/system/
cp scripts/tareas-admin.service /etc/systemd/system/
cp scripts/tareas-mcp.service /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now tareas tareas-admin tareas-mcp
```

## Configuration

All configuration is managed through the **Admin Panel** at `http://localhost:8505`:

| Feature | Admin Tab | Description |
|---------|-----------|-------------|
| General | Allgemein | Server address for email links |
| Users | Benutzer | Create/manage local users |
| LDAP | LDAP | Active Directory connection and sync |
| Nextcloud | Nextcloud | WebDAV file storage integration |
| ONLYOFFICE | ONLYOFFICE | Document Server URL and JWT secret |
| Mail | Mail | SMTP settings and notification templates |
| TLS | TLS | HTTPS certificate paths |
| MCP | MCP | Server status, API tokens, audit log, global kill switch |

### Project view

The task list defaults to descending ID order. The **Tareas** link in the compact
header returns to the task list. The column headings stay visible below the
header and filter bar while scrolling, including when the filters wrap onto
multiple lines.

**Settings → Row animations** controls the transitions for projects and subtasks.
The default **System** option shows whether your browser currently allows motion.
Choose **On** or **Off** to override it in this browser.

Start the search field with **#**, for example **#123**, to find that exact task,
subtask or handoff ID. Names, descriptions, note text and note IDs are excluded
in this mode. Subtask and handoff matches appear as links on the containing
project (or assigned subtask) and open the matching item directly. Only readable
items appear; type, status and category filters still apply. A bare `#` or an
invalid ID returns no matches. Without `#`, the usual name/description filter
continues to apply.

Expanding a project shows its row and details while hiding the other list rows
and the main table header and filter bar. Collapsing it returns you to the
same scroll position in the list, with the current filters and sort order.
The subtask table header stays visible within the project.

Expand a subtask and choose **Projekt verknüpfen** to attach an existing project
or create a child project. Each subtask can have one child project. Its progress
is the percentage of fully completed subtasks in that child project, rounded
down (an empty project gives 0%). Changes propagate through nested projects.
The parent's progress is read-only in the UI, REST and MCP while linked.
The **PID** column shows `<parent project ID>,<parent subtask ID>` and opens
that subtask. The subtask table's **Child** column links to the child project
by its project ID; an en dash indicates that no child project is linked.
Linking or unlinking requires edit access to both sides and does not grant any
additional access. Cycles are rejected. Unlinking or deleting a child project
keeps the parent's last progress and restores manual editing. Deleting a parent
subtask or project detaches its child projects without deleting them.

MCP `create_project` and `update_project` accept `parent_subtask_id`;
`update_project(parent_subtask_id=0)` unlinks. Project responses include
`parent_subtask_id`, `parent_project_id` and `progress_percent`. Subtasks expose
`child_project_id` and `progress_automatic`; attempting to write their linked
progress returns `linked_project_progress_readonly` with field `status_percent`.

Subtask handoffs appear as a responsive grid beside the description. Each compact
widget shows its ID, author, timestamp and a single-line preview of the note.
Drag the separator to adjust the column widths or the bottom handle to resize
their shared height. In projects, handoffs sit between the description and configured file storage.
Drag either divider or focus it and use the arrow keys to resize adjacent panes.
On narrow screens the panes stack.
Click a handoff to open its dialog, or double-click to open a separate browser
window directly. The dialog's **Ausklappen** button also opens a window and retains
unsaved edits. Authors with contribution rights can correct their own handoffs for five minutes
after creation; administrators can edit without that time limit. Revision checks
protect concurrent saves, and saving preserves the original author and timestamp. Description panels retain their size when
switching between reading and editing.

The **Ausklappen** button on project and subtask descriptions opens the same
Markdown editor in a separate window, including the assigned subtask view and
read-only descriptions. Unsaved edits, cursor selection and the draft's original
revision transfer to the window. The inline draft is released only after the
window confirms receipt; blocked pop-ups and load failures leave it in place.
Saving refreshes the original description without discarding another open draft.
Current permissions and revision checks apply on every save, so concurrent edits
produce a conflict and retain the draft. Draft text stays out of URLs and browser
storage.

Dependencies must belong to the same project and cannot form cycles or redundant
direct links. If C depends on B and B depends on A, C only needs B as a direct
predecessor. This is enforced in the UI, REST API and MCP tools, including when
a new indirect path would make an existing direct link redundant. Replace the
predecessor list or remove the redundant link before adding the new connection.

### File storage

Open a task or project and choose **Dateiablage**. Select **Lokale Dateiablage**
to create its own directory on the Tareas server, or **WebDAV-Verzeichnis** to
select an existing directory from the configured Nextcloud share. Local storage
works without a Nextcloud configuration. Both options support the file browser
and ONLYOFFICE editing when ONLYOFFICE is configured.

Select files and folders with checkboxes, Ctrl/Cmd-click or Shift-click in either
the tree or grid view. **Auswahl herunterladen** downloads multiple entries as ZIP;
a single selected file remains a normal file download. The **ZIP ↓** button
downloads the current folder, and folder context menus also offer ZIP downloads.
Archives preserve directory structure and empty folders, including for read-only
members. Downloads allow up to 500 selected paths, 10,000 archive entries, 100
folder levels and 2 GiB of uncompressed file data. Overlapping selections are
included only once. ZIPs are built in temporary server files and cleaned up after
completion, errors or disconnects.

File uploads accept one multipart file up to 500 MiB. The limit is enforced
while receiving the file, including uploads without `Content-Length`.
Oversized uploads stop with HTTP 413 and their temporary files are closed;
the existing stored file is preserved. No size preflight is required.

Double-click a Markdown file to open its formatted preview in a dialog. Text and
script files (including `.txt`, `.ps1`, `.sh`, `.py`, `.js`, JSON and YAML) open as
literal text in the same editor, independently of ONLYOFFICE. Choose **Bearbeiten**
to edit, then **Speichern** or **Abbrechen**, as with project descriptions. Read-only
members can view files. The **Ausklappen** button moves the editor into a separate
browser window and retains unsaved edits; the browser may choose a tab instead.
If pop-ups are blocked, the draft stays in the dialog.

The native editor supports files up to 2 MiB, encoded as UTF-8 (with or without
BOM) or UTF-16 with BOM. It preserves the encoding, BOM and the existing newline
style when saving. Binary files, unsupported encodings and larger files remain
available for download. Saves check the loaded revision and report a conflict if
the file has changed; the editor stays in edit mode and retains the draft.
Revision checks and writes use a shared process lock in the file storage layer,
including saves on ports 8504/8506, MCP writes and uploads. This lock lasts only
for the save operation; opening or editing a file does not reserve it.
Text editing uses
`GET`/`PUT /api/tasks/{id}/files/text?path=...` with the existing file permissions,
CSRF protection and audit logging. A PUT supplies `content` and the `revision`
returned by GET.

Local files are stored in `data/files/task-<ID>/` relative to the installation
directory (`/opt/tareas/data/files/` for the Debian package). Directory names stay
stable when tasks are renamed. Files are served through authenticated APIs using
the task/project permissions. Include `data/files/` along with the database in
backups; this directory is excluded from Git and fits the existing systemd write
permissions.

Use the configuration button in the file browser header to change or remove its
storage. Removing local storage requires confirmation and deletes that task's
directory, including all files and subfolders. Removing a WebDAV assignment keeps
the remote directory and its contents.

Switching storage keeps files in their original location. Reassigning local
storage reuses that task's directory if it still exists. Deleting a task retains
its local directory on disk for manual recovery or cleanup; the deleted task's
files are no longer accessible through the API. Switching storage requires
reopening active Office editors.

### MCP Server

Tareas exposes a Model Context Protocol (MCP) server at `/mcp/` for AI agents and
remote coding assistants, using Streamable HTTP via FastMCP. The dedicated
`tareas-mcp.service` listens on port `8506`. The existing endpoint on port `8504`
remains available, so connected agents do not need to change their configuration.
Both services share the same tool definitions, authentication, tokens, database,
project permissions, audit log and global MCP switch.

Port `8506` exposes MCP, the project file REST API, `/agent-guide.md` and
`/.well-known/tareas-agent.json`. It serves no web UI, login, admin UI or general
task REST API. File requests on this port require a MCP Bearer token even if a
browser session cookie is present. Tokens are checked before reading the request
body and checked again after receiving an upload. This lets a firewall expose only port `8506`
while keeping UI ports `8504` and `8505` internal. The dedicated service uses the
same TLS configuration and certificate as the main app. Use HTTPS for external
access; installation does not change firewall rules.

The Admin MCP tab shows both addresses and uses port `8506` in new connection
examples. Agent guides requested through the dedicated service also use its
address for REST file transfers. The services can restart independently; active
MCP transport sessions belong to the endpoint where they were established.

- Authentication uses `Authorization: Bearer <token>`.
- MCP tokens are created in the Admin Panel under **MCP** and are shown only once.
- Tokens are stored as SHA-256 hashes; revoked tokens stop working immediately.
- Every token is mapped to its own `mcp` user in the database.
- Assigning a project to a user grants access to notes and handoffs on all its subtasks, including writing their own notes and handoffs. Individual subtask assignments are not required for this access.
- The Admin audit log records writes and successful read-only MCP tool calls. Filter by action `read` to see the token, actor, time, tool and explicit target (IDs or file path). Queries and returned content are omitted. `note.update` remains admin-only. `handoff.update` also lets authors with contribution rights correct their own entries within 300 seconds using the revision from `handoff.get/list`; author and creation time are preserved.
- For a shift report, call `recent_activity(since="2026-12-11T00:00:00Z", until="2026-12-12T00:00:00Z")`. The start is inclusive and the end exclusive. Pass `next_cursor` as `cursor` with the same filters to read the next page. Each page checks current read permissions and includes machine-readable `coverage`, even when empty. Events include `entity_name`, `project_name`, `subtask_name` and `actor.display_name`. The feed covers recorded task, subtask, note and handoff events; audit gaps and ambiguous historical entries can be absent.
- Available tools cover projects, subtasks, dependencies, editable notes (`note.*`), handoffs/progress history (`handoff.*`), project files (`file.*`), users, areas, search, assignments, and `whoami`.

Project creators, admins and MCP tokens with global write access or an edit
share for the project can assign a subtask to another user or agent.
Find the active user's ID with `list_users()`, then call
`assign_subtask(subtask_id=42, user_id=7, reason="Ready for review")`.
Use `user_id=0` to clear the assignment. The optional reason appears in the audit log.
`create_subtask` and `update_subtask` accept the same ID as `assigned_to`.
Omitting it assigns a new subtask to the caller and preserves an existing assignment on update.
Creating subtasks still requires separate permission. Being assigned a subtask
does not grant permission to reassign it. The same rules apply to `assign_self`
for subtasks. Only creators and admins can assign top-level tasks and projects.

Use `list_projects_page` for compact project lists. It returns `items`, `total`,
`offset`, `limit`, and `next_offset`; pass `next_offset` as the next request's
`offset` until it is `null`. The default page size is 50, with a maximum of 500.
Descriptions are omitted unless `include_description=true`; use `get_project`
to load a project's full description and subtasks. Results retain visibility
checks and sort by priority descending, creation time descending, then ID
descending. Keep the same filters while paging; concurrent changes can shift
offsets. The existing `list_projects` tool keeps its list response for existing
clients. Both tools filter by the effective project status.

REST and MCP accept the statuses `offen`, `in_arbeit`, `erledigt`, and
`abgebrochen`, and require subtask progress to be an integer from 0 to 100.
Project status follows the web UI: no completed subtasks means `offen`, some
completed subtasks means `in_arbeit`, and all completed subtasks means `erledigt`.
An empty project is `offen`; partially progressed subtasks alone do not change
that status. `abgebrochen` overrides progress until the project is resumed with
`status="offen"`. Ordinary tasks retain a manually set status. A project with
all subtasks completed needs no separate completion call.

MCP tool errors retain `isError=true` and provide `code`, `message`, and, when
applicable, `field`/`fields` in `structuredContent` and as JSON text. Clients can
handle codes such as `invalid_status`, `invalid_progress`, `dependency_cycle`,
and `storage_not_configured` without parsing a localized message. REST clients
keep their existing error response format.

Agents access configured local or WebDAV storage through `file.list`, `file.read`, `file.search`,
`file.write`, `file.mkdir`, `file.move`, and `file.delete`. Pass the project ID as
`task_id` and paths relative to its storage root. Read access allows listing and
reading, edit access allows file changes. Permissions are checked on every call.
`get_project` includes `file_storage_type`; `file.list` includes `can_write` and
pagination via `next_offset` (default 200, maximum 500 entries).

If no storage is configured, expand the task/project in the web UI and use the
**Dateiablage** (file storage) button to choose local storage or WebDAV. Once
configured, storage settings are in the file browser header. Configuration
requires edit access to the task/project (creator, admin,
or an explicit edit share); an assignment alone is insufficient. Reading files
requires read access, while file changes require edit access. MCP file tools
never configure storage automatically.

`file.read` without range parameters returns text as UTF-8 or binary data as Base64,
identified by `encoding`.
`file.write` accepts either encoding and replaces the entire file. Parent folders
must exist. Whole-file MCP reads/writes are limited to 1 MiB per file; use the REST file API or
web UI for larger files. Moves never overwrite existing destinations. Deleting a
folder deletes its contents too; the storage root cannot be deleted through these
tools. Audit entries record the acting user and file operation, without file contents.

For text files, including files larger than 1 MiB, request only the relevant text:

```text
file.read(task_id=75, path="notes.md", start_line=100, line_count=50)
file.search(task_id=75, path="app.log", query="error", context_lines=2, limit=10)
```

Any of `start_line`, `line_count`, `start_column`, or `max_chars` activates range
mode. Defaults are line/column 1, 200 lines and 12,000 characters; limits are
1,000 lines and 32,000 characters per response. Continue with **both** `next_line`
and `next_column` as `start_line` and `start_column` until `eof=true`. This also
preserves text across pages of very long lines. Positions count Unicode characters
from 1. The response includes `source_encoding`, `end_line` and `returned_chars`.

`file.search` performs literal, case-insensitive matching in one file (set
`case_sensitive=true` for exact case), returning the first match on each line.
Queries are 1–256 characters without newlines. Up to 50 matching lines (default
20) include 0–5 context lines before and after (default 2). Each preview line is
limited to 640 characters with its starting column and truncation flags; all
preview text together is limited to 16,000 characters. Follow `next_line` as
`start_line` until `complete=true`; the final page may be empty. Match columns
start at 1 and `end_column` is exclusive. The general `search` tool continues to
search tasks, notes and handoffs.

Both text operations support UTF-8 (optional BOM) and UTF-16 with BOM, strip the
BOM and normalize CRLF/CR to LF without modifying the file. No Base64 in range
mode and no PDF/Office text extraction. They stream at most 64 MiB from the file
start, including skipped content, with a 30-second scan budget per call.
Errors use `file_scan_limit`, `file_scan_timeout`, or `unsupported_text_file`.
Read access is checked before and after the operation, and streams are closed
on early completion and errors. Each call reads the current file; there is no
cross-call snapshot, so refresh positions after file changes. All filtering
runs on the server, without requiring a shell or file-upload support in the MCP client.

The same MCP token also authenticates the REST file API without a browser session.
Send `Authorization: Bearer <token>` on each request. Writes additionally require
`X-Requested-With: XMLHttpRequest`. Paths are relative to the task's configured
local or WebDAV storage. The token user's task permissions, token revocation and
the global MCP switch apply to every request. An explicit authorization header
takes precedence over a session cookie.

| Method | Endpoint | Parameters / body |
|--------|----------|-------------------|
| GET | `/api/tasks/{task_id}/files` | Optional `path` query for a subfolder |
| GET | `/api/tasks/{task_id}/files/download` | `path` query, returns file bytes |
| POST | `/api/tasks/{task_id}/files/archive` | JSON `{"paths": ["folder", "file.txt"]}`, ZIP download with read access. `[""]` selects all storage. Requires `X-Requested-With: XMLHttpRequest` |
| GET | `/api/tasks/{task_id}/files/text` | `path` query, returns text, format, write access and revision, maximum 2 MiB |
| PUT | `/api/tasks/{task_id}/files/text` | `path` query, JSON `{"content": "text", "revision": "<revision from GET>"}` |
| POST | `/api/tasks/{task_id}/files/upload` | Multipart field `file`, optional folder `path` query, maximum 500 MiB |
| POST | `/api/tasks/{task_id}/files/mkdir` | JSON `{"name": "folder"}`, optional parent `path` query |
| PUT | `/api/tasks/{task_id}/files/move` | JSON `{"source": "old.txt", "destination": "new.txt"}` |
| DELETE | `/api/tasks/{task_id}/files` | `path` query, folders are deleted recursively |

Other REST endpoints, storage configuration and the Office editor still require
a browser session.

For using Tareas as the planning layer in another repository, see
[Tareas Agent Guide](docs/tareas-agent-guide.md). The guide includes the
recommended `AGENTS.md` snippet, Codex/Claude MCP setup, verification steps,
and secret-handling rules.

Running Tareas instances also expose token-free bootstrap endpoints directly:

- `GET /agent-guide.md` - Markdown guide for agents and humans
- `GET /.well-known/tareas-agent.json` - machine-readable URLs, MCP metadata, and `AGENTS.md` snippet

### Efficient agent workflows

Use `get_project(..., include_description=false)` and
`list_subtasks(..., include_description=false)` for outlines.
`update_project` and `update_subtask` return only `{"ok": true}` on success,
including description changes and unchanged values. There is no `compact`
parameter. Read the current state and description revision with `get_project`
or `get_subtask` when needed. `patch_description` still returns the new revision;
errors retain their structured codes and messages.
Optional `reason` (at most 1000 Unicode characters,
blank means none) is stored separately in the audit log and displayed in Admin.

`get_project_status(project_id)` returns a consistent snapshot of visible work,
counts, dependency readiness and each subtask's latest handoff preview (at most
200 characters). Load a handoff using `handoff.get(task_id, handoff_id)`.
With project read access, `project.description_revision` provides the revision
for `update_project` or `patch_description` without loading description texts.
Completed work is never ready; cancellation prevents starting open work; linked
child projects are delegated work; project node `0` is a start anchor. Hidden
predecessors produce `restricted`, without exposing their IDs or progress.
IDs are stable, positions are display order, and names are subject titles such
as “Check port 443”, without a position prefix. Existing names are not rewritten.

Description reads include `description_revision`. Send it with full-text
updates or use `patch_description(task_id, revision, operation, text,
old_text=None, subtask_id=None)`: exact append or unique exact replacement,
without automatic newlines. Partial changes require a revision and preserve
Markdown/legacy format. REST has matching `PATCH /api/tasks/{id}/description`
and `/api/subtasks/{id}/description` endpoints. Concurrent changes return 409 /
`revision_conflict`; browser drafts retain the original revision even after a
row reload. Legacy full-text writes without revision remain unconditional.

`file.append(task_id, path, content)` appends exact UTF-8 to an existing file,
preserving its BOM and existing bytes, with a 1 MiB total limit. No automatic
newline, UTF-16, binary input or creation. Local and WebDAV appends share the
process lock with other Tareas saves. External WebDAV writers do not use that
lock. After an uncertain network failure, read before retrying to avoid duplicates.

`search(query, limit=20, project_id=None, types=None, since=None)` now uses FTS5:
AND across words, quoted phrases, and `word*` prefixes (not arbitrary substrings).
It ranks all content types together and returns bounded context around matches.
`types=["handoff"]` selects project and subtask handoffs. `since` is inclusive
ISO8601 with a timezone; notes use update time, other content creation time.
Rights and filters apply before the limit. `snippet` stays plain text;
`snippet_html` adds escaped highlighting. This replaces legacy substring LIKE
semantics. The [Agent Guide](docs/tareas-agent-guide.md) documents syntax,
compatibility, limits, errors and index maintenance in detail.

SQLite must provide FTS5/unicode61. Startup installs/backfills the search index
atomically; triggers cover updates and cascading deletions. Repeated startup is
safe, and missing FTS5 produces a clear startup error. Back up `data/tareas.db`
before upgrades. Administrators can rebuild the index with
`dashboard.search_service.rebuild_search_index(db)` inside `db_transaction()`.

### Default Credentials

On first start, create an admin user via the admin panel. The first user created automatically gets admin privileges.

### Database

Tareas uses **SQLite** with WAL mode. The database is stored at `data/tareas.db` and created automatically on first start. No external database server required.

## Architecture

```
Tareas/
├── dashboard/
│   ├── app.py              # Main FastAPI app (Port 8504)
│   ├── admin_app.py         # Admin FastAPI app (Port 8505)
│   ├── mcp_app.py           # Dedicated MCP and file API (Port 8506)
│   ├── mcp_transport.py     # Shared MCP transport, lifecycle and authentication
│   ├── api_*.py             # API routers (tasks, auth, teams, etc.)
│   ├── mcp_server.py        # MCP tools for AI agents
│   ├── components/          # Reusable Python components
│   ├── static/
│   │   ├── css/             # Stylesheets (theme, components)
│   │   └── js/              # Frontend JavaScript (SPA)
│   └── templates/           # HTML templates
├── scripts/                 # Systemd service files
├── packaging/               # .deb package configuration
├── data/                    # SQLite database (created at runtime)
├── requirements.txt
└── version.txt
```

### Tech Stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.10+, FastAPI, Uvicorn |
| Frontend | Vanilla JavaScript (no framework), CSS Custom Properties |
| Database | SQLite (WAL mode, foreign keys) |
| Auth | bcrypt + itsdangerous (cookie sessions) |
| Encryption | Fernet (credentials at rest) |
| File Storage | Nextcloud WebDAV proxy |
| Documents | ONLYOFFICE via WOPI |
| Directory | LDAP/Active Directory (ldap3) |
| AI Agent Interface | MCP via FastMCP, Bearer tokens, audit log |

## Development

```bash
# Run in development mode
source venv/bin/activate
python dashboard/app.py        # Main app on :8504
python dashboard/admin_app.py  # Admin app on :8505
python dashboard/mcp_app.py    # Dedicated MCP on :8506; :8504/mcp/ stays available
```

### Adding a New Tab

1. Create JS file: `dashboard/static/js/tab_example.js`
2. Define init function: `async function initExampleTab() { ... }`
3. Register in `app_core.js`: add to `switchTab()` and `tabMap`/`buildPath`
4. Add to `index.html`: tab link in `<nav class="tabs">` + `<script>` include
5. Optional: add API router in a new `api_example.py`

### Components

- **ExpandableTable** - Sortable, filterable table with expandable detail rows
- **KPI Cards** - Dashboard widgets with KPI cards and sections
- **Markdown Editor** - Formatted reading view, source editing, and sanitized rendering. The legacy WYSIWYG component remains in the codebase.

## Security

- CSRF protection (X-Requested-With header validation)
- Content Security Policy (CSP) headers
- Rate limiting on login and password changes
- SQL identifier whitelisting
- HTML sanitization (XSS prevention)
- Fernet encryption for stored credentials
- MCP tokens stored as hashes; global MCP kill switch
- Audit logging for MCP and relevant write operations
- Path traversal protection for file operations
- Systemd hardening (NoNewPrivileges, ProtectSystem, PrivateTmp)

## License

[MIT](LICENSE)
