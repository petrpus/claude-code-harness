#!/usr/bin/env python3
"""skills/worklog/worklog-app.py — local review-and-log page for /worklog --harvest, --clockify and --workoholic.

    worklog-app.py <batch.json> --from YYYY-MM-DD --to YYYY-MM-DD
                   [--service harvest|clockify|workoholic] [--project ID] [--repo KEY]
                   [--task-name NAME] [--port N] [--idle-minutes N] [--open]
                   [--relay DIR] [--catalog FILE] [--relay-timeout SECONDS]
    worklog-app.py --watch DIR [--once]
    worklog-app.py --answer DIR REQUEST_ID < answer.json

Serves one page on 127.0.0.1: a project select, the user's entries in the
time tracker (--service, default harvest) for that project and task in the
window, and an editable proposal per day with a button that creates or
updates the entry. Every tracker call goes through the service's script next
to this file (harvest.sh or clockify.sh, which share one command contract),
so the token stays in that script's config and never reaches this process's
responses or the page.

The batch file holds the proposals ([{date, hours, notes}]) the skill derived
from the commits; each applied row gets its entry_id written back, so a rerun
of the page shows what already went to the tracker.

Project choice: a project remembered for --repo in the service's projects map
($HARVEST_PROJECTS, default ~/.config/harvest/projects.json, or
$CLOCKIFY_PROJECTS, default ~/.config/clockify/projects.json) wins over
--project, the skill's guess from context. Changing the select remembers the
new choice for --repo.

Ids are opaque: Harvest's are integers, Clockify's 24-hex-digit strings. A
Clockify project without any task is logged without one; a project whose
tasks do not include --task-name cannot be chosen, in either service.

Guards: the server binds 127.0.0.1 only, answers only to a Host header naming
that address and port (no DNS rebinding), and every /api call must carry the
per-run key from the URL fragment in an X-Worklog-Key header — a custom header
cross-site pages cannot send without a CORS preflight this server never grants.
A create on a day that already holds an entry of the project and task is
refused unless the page says the user picked "New entry", so a stale or failed
read of the entries cannot double-log a day.

Workoholic has no script: it is reached through an MCP connector that only
the agent running the skill can call. Its backend is a relay over the --relay
directory. The agent writes what the connector returned before the server
starts (--catalog: projects and work types; DIR/entries.json: the window's
time entries), the server appends each write the user clicks to
DIR/requests.jsonl and holds the page's request open, `--watch DIR` hands the
request to the agent as a line of stdout, and the agent answers it with
`--answer DIR ID` after calling the connector. The connector creates entries
but cannot change them, so the page offers no update for this service. A
workoholic.sh with the scripts' command contract would replace the relay by
changing the service's "backend" below.

Prints the page URL as the first stdout line, then one JSON line per applied
entry. Exits when the page sends Done, or after --idle-minutes without a
request (default 45; an open page pings every minute).
"""

import argparse
import datetime as dt
import hmac
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
PAGE = HERE / "worklog-app.html"
MAX_BODY = 1 << 20


def _harvest_id(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _clockify_id(value):
    return value.lower() if isinstance(value, str) and re.fullmatch(r"[0-9a-fA-F]{24}", value) else None


UUID_TEXT = r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}"


def _uuid_id(value):
    return value.lower() if isinstance(value, str) and re.fullmatch(UUID_TEXT, value) else None


SERVICES = {
    "harvest": {
        "name": "Harvest",
        "flag": "--harvest",
        "backend": "script",
        "script": HERE / "harvest.sh",
        "projects_map": Path(os.environ.get("HARVEST_PROJECTS", Path.home() / ".config/harvest/projects.json")),
        "id": _harvest_id,
        "id_text": r"[0-9]{1,15}",
        "id_from_text": int,
        # Harvest has no entry without a task.
        "task_optional": False,
        "billable": False,
    },
    "clockify": {
        "name": "Clockify",
        "flag": "--clockify",
        "backend": "script",
        "script": HERE / "clockify.sh",
        "projects_map": Path(os.environ.get("CLOCKIFY_PROJECTS", Path.home() / ".config/clockify/projects.json")),
        "id": _clockify_id,
        "id_text": r"[0-9a-fA-F]{24}",
        "id_from_text": str.lower,
        # A Clockify project may have no tasks at all; its entries carry none.
        "task_optional": True,
        # Clockify does not take a project's billable default on create.
        "billable": True,
    },
    "workoholic": {
        "name": "Workoholic",
        "flag": "--workoholic",
        "backend": "relay",
        "projects_map": Path(os.environ.get("WORKOHOLIC_PROJECTS", Path.home() / ".config/workoholic/projects.json")),
        "catalog": Path(os.environ.get("WORKOHOLIC_CATALOG", Path.home() / ".config/workoholic/catalog.json")),
        "id": _uuid_id,
        "id_text": UUID_TEXT,
        "id_from_text": str.lower,
        # Work types are global: every project has every one of them.
        "task_optional": False,
        "billable": False,
    },
}


class ServiceError(Exception):
    """The service script failed or the tracker refused → 502."""


class Conflict(Exception):
    """The request would double-log a day → 409."""


SERVICE = SERVICES["harvest"]


def service(*args):
    script = SERVICE["script"]
    proc = subprocess.run(["bash", str(script), *args], capture_output=True, text=True, encoding="utf-8")
    if proc.returncode != 0:
        raise ServiceError(proc.stderr.strip() or f"{script.name} {args[0]} exited {proc.returncode}")
    return json.loads(proc.stdout) if proc.stdout.strip() else None


def service_with_notes(args, notes):
    # Notes go through a file: they are free text of any length.
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as f:
        f.write(notes)
        path = f.name
    try:
        return service(*args, "--notes-file", path)
    finally:
        os.unlink(path)


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_json(path, data):
    # A unique temp name in the same directory: two servers (two repos) may
    # write the projects map at the same time.
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        os.replace(tmp, path)
    except BaseException:
        os.unlink(tmp)
        raise


def read_projects_map():
    path = SERVICE["projects_map"]
    try:
        mapping = read_json(path, {})
    except ValueError:
        mapping = None
    if not isinstance(mapping, dict):
        print(f"worklog-app: ignoring unreadable {path}", file=sys.stderr, flush=True)
        return {}
    return mapping


def as_id(value):
    """A service id from JSON, normalised, or None when it is not one."""
    return SERVICE["id"](value)


def is_hours(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value <= 24


def check_batch(batch):
    if not isinstance(batch, list) or not all(isinstance(r, dict) and isinstance(r.get("date"), str) for r in batch):
        return "must hold a JSON array of {date, hours, notes} objects"
    dates = [r["date"] for r in batch]
    if len(dates) != len(set(dates)):
        return "holds a date twice"
    return None


class ScriptBackend:
    """Harvest and Clockify: every call runs the service's script."""

    can_update = True

    def projects(self):
        return service("projects")

    def entries(self, date_from, date_to, project_id):
        return service("entries", date_from, date_to, "--project", str(project_id))

    def log(self, date, hours, project, notes, existing):
        args = ["log", date, str(hours), "--project", str(project["project_id"])]
        if project["task_id"] is not None:
            args += ["--task", str(project["task_id"])]
        if SERVICE["billable"] and isinstance(project["billable"], bool):
            args += ["--billable", "true" if project["billable"] else "false"]
        return service_with_notes(args, notes)

    def update(self, entry_id, hours, notes):
        return service_with_notes(["update", str(entry_id), "--hours", str(hours)], notes)

    def close(self, reason):
        pass


def relay_entry(raw):
    """A Workoholic time entry, as the connector lists it, in the scripts' entry shape."""
    if not isinstance(raw, dict):
        raise ValueError("a time entry must be an object")
    ids = {k: _uuid_id(raw.get(k)) for k in ("id", "project_id", "work_type_id")}
    minutes, day = raw.get("minutes"), raw.get("day")
    if None in ids.values():
        raise ValueError(f"time entry {raw.get('id')!r} lacks a valid id, project_id or work_type_id")
    if not isinstance(minutes, int) or isinstance(minutes, bool) or minutes < 0:
        raise ValueError(f"time entry {ids['id']} has no whole number of minutes")
    try:
        dt.date.fromisoformat(day)
    except (TypeError, ValueError):
        raise ValueError(f"time entry {ids['id']} has no YYYY-MM-DD day") from None
    return {
        "id": ids["id"],
        "date": day,
        "hours": round(minutes / 60, 4),
        "notes": raw.get("description") or "",
        "project_id": ids["project_id"],
        "task_id": ids["work_type_id"],
    }


def check_answer(answer):
    """Why an agent's answer to a relay request is unusable, or None."""
    if not isinstance(answer, dict):
        return "must be a JSON object"
    if "error" in answer:
        if not isinstance(answer["error"], str) or not answer["error"].strip() or "entry_id" in answer:
            return 'takes either "entry_id" or a non-empty "error" text'
        if "day_entries" in answer:
            if not isinstance(answer["day_entries"], list):
                return '"day_entries" must be a list of time entries'
            try:
                for e in answer["day_entries"]:
                    relay_entry(e)
            except ValueError as e:
                return str(e)
        return None
    if _uuid_id(answer.get("entry_id")) is None:
        return '"entry_id" must be the id of the created time entry'
    return None


def relay_requests(directory):
    try:
        lines = (Path(directory) / "requests.jsonl").read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return []
    return [json.loads(line) for line in lines if line.strip()]


def relay_answer_path(directory, request_id):
    return Path(directory) / f"answer-{request_id}.json"


class RelayBackend:
    """Workoholic: reads come from what the agent fetched, writes wait for the agent."""

    can_update = False

    def __init__(self, directory, catalog, timeout):
        self.dir = Path(directory)
        self.timeout = timeout
        self.lock = threading.Lock()
        self.outstanding = {}
        clients, work_types = catalog.get("clients"), catalog.get("work_types")
        if not isinstance(clients, list) or not isinstance(work_types, list):
            raise ValueError("the catalog must hold the connector's clients and work_types lists")
        tasks = [{"task_id": _uuid_id(t.get("id")), "task": t.get("name")} for t in work_types]
        self.catalog = [
            {"project_id": _uuid_id(p.get("id")), "client": c.get("name"), "project": p.get("name"),
             "tasks": tasks, "billable": None}
            for c in clients for p in c.get("projects", [])
        ]
        if any(t["task_id"] is None or not isinstance(t["task"], str) for t in tasks) or any(
            p["project_id"] is None or not isinstance(p["project"], str) for p in self.catalog
        ):
            raise ValueError("the catalog holds a project or work type without a valid id and name")
        listed = read_json(self.dir / "entries.json", None)
        if not isinstance(listed, dict) or not isinstance(listed.get("entries"), list):
            raise ValueError(f"{self.dir / 'entries.json'} must hold the connector's time-entry listing")
        self.cache = [relay_entry(e) for e in listed["entries"]]
        # A rerun on the same window starts from the fresh listing, not from
        # the previous run's requests.
        for stale in [self.dir / "requests.jsonl", self.dir / "closed", *self.dir.glob("answer-*.json")]:
            stale.unlink(missing_ok=True)
        (self.dir / "requests.jsonl").touch()
        (self.dir / "server.pid").write_text(f"{os.getpid()}\n", encoding="utf-8")

    def projects(self):
        return self.catalog

    def entries(self, date_from, date_to, project_id):
        with self.lock:
            self._absorb()
            return [dict(e) for e in self.cache if e["project_id"] == project_id and date_from <= e["date"] <= date_to]

    def log(self, date, hours, project, notes, existing):
        minutes = round(hours * 60)
        if not notes.strip():
            raise ValueError("Workoholic needs a description")
        if len(notes) > 2000:
            raise ValueError("Workoholic takes at most 2000 characters of description")
        if minutes < 1:
            raise ValueError("Workoholic needs at least a minute")
        request_id = secrets.token_hex(6)
        request = {
            "id": request_id,
            "cmd": "log",
            "day": date,
            "duration": f"{minutes // 60}:{minutes % 60:02d}",
            "project_id": project["project_id"],
            "work_type_id": project["task_id"],
            "description": notes,
            "idempotency_key": f"worklog-{request_id}",
            # What the page showed for this day; the agent refuses when
            # Workoholic holds something else by now.
            "expect_entry_ids": existing,
        }
        with self.lock:
            self._absorb()
            if any(r["day"] == date and r["project_id"] == request["project_id"] for r in self.outstanding.values()):
                raise Conflict(
                    f"an earlier send for {date} is still waiting for Claude — it may yet reach Workoholic; "
                    "wait for it, or check the day in Workoholic before sending again"
                )
            self.outstanding[request_id] = request
            with open(self.dir / "requests.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps(request, ensure_ascii=False) + "\n")
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            with self.lock:
                answer = self._answer(request_id)
                if answer is not None:
                    return self._settle(request_id, answer)
            time.sleep(0.2)
        raise ServiceError(
            f"Claude did not answer within {round(self.timeout)} s — is the /worklog session still running? "
            "The request stays open; if it is answered later, a reload shows the entry."
        )

    def update(self, entry_id, hours, notes):
        raise ValueError("Workoholic entries cannot be changed from here — edit them in Workoholic")

    def close(self, reason):
        write_json(self.dir / "closed", {"exit": reason})

    def _answer(self, request_id):
        try:
            answer = read_json(relay_answer_path(self.dir, request_id), None)
        except ValueError:
            return None
        return answer if answer is not None and check_answer(answer) is None else None

    def _settle(self, request_id, answer):
        request = self.outstanding.pop(request_id)
        if "error" in answer:
            if "day_entries" in answer:
                self.cache = [e for e in self.cache if e["date"] != request["day"]]
                self.cache += [relay_entry(e) for e in answer["day_entries"]]
            raise ServiceError(answer["error"])
        hours, minutes = request["duration"].split(":")
        entry = {
            "id": _uuid_id(answer["entry_id"]),
            "date": request["day"],
            "hours": round((int(hours) * 60 + int(minutes)) / 60, 4),
            "notes": request["description"],
            "project_id": request["project_id"],
            "task_id": request["work_type_id"],
        }
        self.cache.append(entry)
        return entry

    def _absorb(self):
        # A request the page stopped waiting for may have been answered since.
        for request_id in list(self.outstanding):
            answer = self._answer(request_id)
            if answer is not None:
                try:
                    self._settle(request_id, answer)
                except ServiceError:
                    pass


BACKEND = ScriptBackend()


class App:
    def __init__(self, opts):
        self.opts = opts
        self.key = secrets.token_urlsafe(24)
        self.lock = threading.Lock()
        self.last_request = time.monotonic()
        self.done = threading.Event()
        self.projects = None

    # ------------------------------------------------------------ state ---
    def window(self):
        start = dt.date.fromisoformat(self.opts.date_from)
        end = dt.date.fromisoformat(self.opts.date_to)
        return [(start + dt.timedelta(days=i)).isoformat() for i in range((end - start).days + 1)]

    def batch(self):
        batch = read_json(self.opts.batch, [])
        problem = check_batch(batch)
        if problem:
            raise ValueError(f"{self.opts.batch} {problem}")
        return batch

    def load_projects(self):
        if self.projects is None:
            want = self.opts.task_name.casefold()
            self.projects = []
            for p in BACKEND.projects():
                task_id = next((t["task_id"] for t in p["tasks"] if t["task"].casefold() == want), None)
                self.projects.append({
                    "project_id": as_id(p["project_id"]),
                    "label": f'{p["client"]} / {p["project"]}' if p.get("client") else p["project"],
                    "task_id": task_id,
                    "loggable": task_id is not None or (SERVICE["task_optional"] and not p["tasks"]),
                    "billable": p.get("billable"),
                })
        return self.projects

    def selected_project(self):
        ids = {p["project_id"] for p in self.load_projects() if p["loggable"]}
        remembered = read_projects_map().get(self.opts.repo) if self.opts.repo else None
        for candidate in (as_id(remembered), self.opts.project):
            if candidate is not None and candidate in ids:
                return candidate
        return None

    def state(self):
        rows = {r["date"]: r for r in self.batch()}
        return {
            "service": SERVICE["name"],
            "flag": SERVICE["flag"],
            "can_update": BACKEND.can_update,
            "relayed": SERVICE["backend"] == "relay",
            "from": self.opts.date_from,
            "to": self.opts.date_to,
            "task_name": self.opts.task_name,
            "projects": self.load_projects(),
            "project_id": self.selected_project(),
            "rows": [
                {
                    "date": d,
                    "hours": rows.get(d, {}).get("hours"),
                    "notes": rows.get(d, {}).get("notes") or "",
                    "entry_id": rows.get(d, {}).get("entry_id"),
                }
                for d in reversed(self.window())
            ],
        }

    def project(self, project_id):
        for p in self.load_projects():
            if p["project_id"] == project_id and p["loggable"]:
                return p
        raise ValueError(f"project {project_id} has no active {self.opts.task_name} task")

    def task_for(self, project_id):
        return self.project(project_id)["task_id"]

    def entries(self, project_id):
        task_id = self.task_for(project_id)
        rows = BACKEND.entries(self.opts.date_from, self.opts.date_to, project_id)
        return [e for e in rows if e["task_id"] == task_id]

    # ----------------------------------------------------------- writes ---
    def remember(self, project_id):
        self.project(project_id)
        if not self.opts.repo:
            return
        with self.lock:
            mapping = read_projects_map()
            mapping[self.opts.repo] = project_id
            write_json(SERVICE["projects_map"], mapping)

    def apply(self, body):
        project_id, date, hours = as_id(body.get("project_id")), body.get("date"), body.get("hours")
        notes, raw_entry, new = body.get("notes", ""), body.get("entry_id"), body.get("new") is True
        entry_id = None if raw_entry is None else as_id(raw_entry)
        if project_id is None:
            raise ValueError(f"project_id must be a {SERVICE['name']} id")
        if date not in self.window():
            raise ValueError(f"{date} is outside the window")
        if not is_hours(hours):
            raise ValueError("hours must be a number in (0, 24]")
        if not isinstance(notes, str):
            raise ValueError("notes must be text")
        if raw_entry is not None and entry_id is None:
            raise ValueError(f"entry_id must be a {SERVICE['name']} id or null")
        # Re-read the tracker on every write: the page's copy may be stale (a
        # second tab, an entry added in the tracker meanwhile).
        existing = [as_id(e["id"]) for e in self.entries(project_id) if e["date"] == date]
        if entry_id is not None:
            if entry_id not in existing:
                raise ValueError(f"entry {entry_id} is not a {self.opts.task_name} entry of this project on {date}")
            entry = BACKEND.update(entry_id, hours, notes)
            action = "updated"
        else:
            if existing and not new:
                raise Conflict(
                    f"{date} already holds entry {', '.join(f'#{i}' for i in existing)} in {SERVICE['name']} — "
                    "reload the page, or pick “New entry” to add another one"
                )
            entry = BACKEND.log(date, hours, self.project(project_id), notes, existing)
            action = "created"
        print(json.dumps({"action": action, "date": date, "hours": hours, "entry_id": entry["id"]}), flush=True)
        result = {"action": action, "entry": entry}
        # The tracker already holds the entry; a failed write-back must not hide that.
        try:
            with self.lock:
                batch = self.batch()
                row = next((r for r in batch if r["date"] == date), None)
                if row is None:
                    row = {"date": date}
                    batch.append(row)
                    batch.sort(key=lambda r: r["date"], reverse=True)
                row.update(hours=hours, notes=notes, entry_id=entry["id"], project_id=project_id)
                write_json(self.opts.batch, batch)
        except (OSError, ValueError) as e:
            result["warning"] = f"entry #{entry['id']} is in {SERVICE['name']}, but {self.opts.batch} was not updated: {e}"
        return result


def make_handler(app, host_ok):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, code, payload):
            data = json.dumps(payload, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.write(data)

        def guarded(self):
            app.last_request = time.monotonic()
            if self.headers.get("Host") not in host_ok:
                self.send(403, {"error": "wrong host"})
                return False
            path = urlparse(self.path).path
            if path.startswith("/api/") and not hmac.compare_digest(
                self.headers.get("X-Worklog-Key", "").encode(), app.key.encode()
            ):
                self.send(403, {"error": "missing or wrong key"})
                return False
            return True

        def run(self, fn):
            try:
                self.send(200, fn())
            except ValueError as e:
                self.send(400, {"error": str(e)})
            except Conflict as e:
                self.send(409, {"error": str(e)})
            except ServiceError as e:
                self.send(502, {"error": str(e)})

        def do_GET(self):
            if not self.guarded():
                return
            url = urlparse(self.path)
            if url.path == "/":
                csp = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; connect-src 'self'"
                data = PAGE.read_bytes()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.send_header("Content-Security-Policy", csp)
                self.send_header("Cache-Control", "no-store")
                self.send_header("Referrer-Policy", "no-referrer")
                self.end_headers()
                self.wfile.write(data)
            elif url.path == "/api/state":
                self.run(app.state)
            elif url.path == "/api/ping":
                self.send(200, {})
            elif url.path == "/api/entries":
                project = parse_qs(url.query).get("project", [""])[0]
                if not re.fullmatch(SERVICE["id_text"], project):
                    self.send(400, {"error": f"project must be a {SERVICE['name']} id"})
                    return
                self.run(lambda: app.entries(SERVICE["id_from_text"](project)))
            else:
                self.send(404, {"error": "not found"})

        def do_POST(self):
            if not self.guarded():
                return
            if self.headers.get_content_type() != "application/json":
                self.send(415, {"error": "JSON only"})
                return
            length = self.headers.get("Content-Length", "")
            if not re.fullmatch(r"[0-9]{1,8}", length) or int(length) > MAX_BODY:
                self.send(400, {"error": "missing or oversized body"})
                return
            try:
                body = json.loads(self.rfile.read(int(length)) or b"{}")
            except ValueError:
                self.send(400, {"error": "unreadable JSON"})
                return
            if not isinstance(body, dict):
                self.send(400, {"error": "expected a JSON object"})
                return
            path = urlparse(self.path).path
            if path == "/api/project":
                project_id = as_id(body.get("project_id"))
                if project_id is None:
                    self.send(400, {"error": f"project_id must be a {SERVICE['name']} id"})
                    return
                self.run(lambda: (app.remember(project_id), {"project_id": project_id})[1])
            elif path == "/api/apply":
                self.run(lambda: app.apply(body))
            elif path == "/api/done":
                self.send(200, {"done": True})
                app.done.set()
            else:
                self.send(404, {"error": "not found"})

    return Handler


def watch_main(directory, once):
    """Print each relay request that has no answer yet; end with the server."""
    seen = set()
    while True:
        emitted = False
        for request in relay_requests(directory):
            if request["id"] not in seen and not relay_answer_path(directory, request["id"]).exists():
                seen.add(request["id"])
                emitted = True
                print(json.dumps(request, ensure_ascii=False), flush=True)
        if once and emitted:
            return 0
        closed = Path(directory) / "closed"
        if closed.exists():
            print(closed.read_text(encoding="utf-8").strip(), flush=True)
            return 0
        try:
            os.kill(int((Path(directory) / "server.pid").read_text(encoding="utf-8")), 0)
        except (OSError, ValueError):
            print(json.dumps({"exit": "server gone"}), flush=True)
            return 0
        time.sleep(0.5)


def answer_main(directory, request_id):
    """Store the agent's answer to a relay request, read from stdin."""
    if request_id not in {r["id"] for r in relay_requests(directory)}:
        sys.exit(f"worklog-app: no request {request_id} in {directory}")
    path = relay_answer_path(directory, request_id)
    if path.exists():
        sys.exit(f"worklog-app: request {request_id} is already answered")
    try:
        answer = json.load(sys.stdin)
    except ValueError:
        sys.exit("worklog-app: the answer on stdin is not valid JSON")
    problem = check_answer(answer)
    if problem:
        sys.exit(f"worklog-app: the answer {problem}")
    write_json(path, answer)
    return 0


def main():
    global SERVICE, BACKEND
    if len(sys.argv) >= 3 and sys.argv[1] == "--watch" and sys.argv[3:] in ([], ["--once"]):
        return watch_main(sys.argv[2], sys.argv[3:] == ["--once"])
    if len(sys.argv) == 4 and sys.argv[1] == "--answer":
        return answer_main(sys.argv[2], sys.argv[3])
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("batch")
    ap.add_argument("--from", dest="date_from", required=True)
    ap.add_argument("--to", dest="date_to", required=True)
    ap.add_argument("--service", choices=sorted(SERVICES), default="harvest")
    ap.add_argument("--project")
    ap.add_argument("--repo", default="")
    ap.add_argument("--task-name", default="Programming")
    ap.add_argument("--port", type=int, default=0)
    ap.add_argument("--idle-minutes", type=float, default=45)
    ap.add_argument("--open", action="store_true", help="open the page in the default browser")
    ap.add_argument("--relay", help="directory the agent and the server exchange requests in (workoholic)")
    ap.add_argument("--catalog", help="the connector's projects and work types (workoholic)")
    ap.add_argument("--relay-timeout", type=float, default=180)
    opts = ap.parse_args()
    try:
        start = dt.date.fromisoformat(opts.date_from)
        end = dt.date.fromisoformat(opts.date_to)
    except ValueError:
        ap.error("--from and --to must be YYYY-MM-DD")
    if end < start or (end - start).days > 62:
        ap.error("the window must run forward and span at most 63 days")
    SERVICE = SERVICES[opts.service]
    if SERVICE["backend"] == "relay":
        if not opts.relay or not Path(opts.relay).is_dir():
            ap.error(f"--service {opts.service} needs --relay with an existing directory")
        catalog = Path(opts.catalog) if opts.catalog else SERVICE["catalog"]
        try:
            BACKEND = RelayBackend(opts.relay, read_json(catalog, {}), opts.relay_timeout)
        except (ValueError, AttributeError) as e:
            ap.error(f"{catalog} or {opts.relay}: {e}")
    if opts.project is not None:
        if not re.fullmatch(SERVICE["id_text"], opts.project):
            ap.error(f"--project must be a {SERVICE['name']} id")
        opts.project = SERVICE["id_from_text"](opts.project)
    try:
        problem = check_batch(read_json(opts.batch, []))
    except ValueError:
        problem = "is not valid JSON"
    if problem:
        ap.error(f"{opts.batch} {problem}")

    app = App(opts)
    server = ThreadingHTTPServer(("127.0.0.1", opts.port), None)
    port = server.server_address[1]
    server.RequestHandlerClass = make_handler(app, {f"127.0.0.1:{port}", f"localhost:{port}"})
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/#k={app.key}"
    print(url, flush=True)
    if opts.open:
        webbrowser.open(url)

    reason = "done"
    while not app.done.wait(5):
        if time.monotonic() - app.last_request > opts.idle_minutes * 60:
            reason = "idle"
            break
    print(json.dumps({"exit": reason}), flush=True)
    BACKEND.close(reason)
    server.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
