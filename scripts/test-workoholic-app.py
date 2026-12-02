"""scripts/test-workoholic-app.py — drives skills/worklog/worklog-app.py --service workoholic.

Called by scripts/test-workoholic.sh with APP (the server script) and T (an
empty temp directory). Workoholic has no script and no HTTP API here: the
server relays every write to the agent through a directory. This test plays
the agent — it reads requests with `--watch`, answers them with `--answer` —
and checks the reads served from the connector's listings, the refusal of
updates, the double-log guards, what happens when nobody answers or answers
late, and a watch started before the server. The
guards shared by every service (key, Host, body checks) are covered by
scripts/test-harvest-app.py.
"""

import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

APP, T = os.environ["APP"], Path(os.environ["T"])
RELAY, CATALOG, BATCH, PROJECTS = T / "relay", T / "catalog.json", T / "batch.json", T / "projects.json"
P1, P2 = "aaaaaaaa-0000-4000-8000-000000000001", "aaaaaaaa-0000-4000-8000-000000000002"
PROG, PM = "bbbbbbbb-0000-4000-8000-000000000001", "bbbbbbbb-0000-4000-8000-000000000002"
E1, E2, E3, E4, E9 = (f"cccccccc-0000-4000-8000-00000000000{i}" for i in (1, 2, 3, 4, 9))
NEW1, NEW2, NEW3 = (f"dddddddd-0000-4000-8000-00000000000{i}" for i in (1, 2, 3))
fails = 0


def check(cond, good, bad):
    global fails
    print(f"  ✓ {good}" if cond else f"  ✗ {bad}")
    fails += 0 if cond else 1


def entry(entry_id, day, minutes, project, work_type, description):
    return {"id": entry_id, "day": day, "minutes": minutes, "duration": f"{minutes // 60}:{minutes % 60:02d}",
            "project_id": project, "work_type_id": work_type, "description": description, "todo_id": None}


RELAY.mkdir()
CATALOG.write_text(json.dumps({
    "clients": [{"id": "eeeeeeee-0000-4000-8000-000000000001", "name": "Acme",
                 "projects": [{"id": P1.upper(), "name": "Intranet"}, {"id": P2, "name": "Web"}]}],
    "work_types": [{"id": PM, "name": "Project Management"}, {"id": PROG, "name": "Programming"}],
    "default_work_type_id": PM,
}))
(RELAY / "entries.json").write_text(json.dumps({"total": {"minutes": 300}, "entries": [
    entry(E1, "2026-10-14", 120, P1, PROG, "old work"),
    entry(E2, "2026-10-14", 60, P1, PM, "a meeting"),
    entry(E3, "2026-10-14", 120, P2, PROG, "another project"),
    entry(E4, "2026-10-13", 30, P2, PROG, "another project, another day"),
]}))
(RELAY / "answer-stale.json").write_text("{}")
BATCH.write_text(json.dumps([{"date": "2026-10-15", "hours": 1.5, "notes": "theme"}]))
env = {**os.environ, "WORKOHOLIC_PROJECTS": str(PROJECTS)}
base_args = [sys.executable, APP, str(BATCH), "--from", "2026-10-13", "--to", "2026-10-15", "--service", "workoholic"]

refused = subprocess.run(base_args, env=env, capture_output=True, text=True)
check(refused.returncode == 2 and "--relay" in refused.stderr, "the server refuses to start without a relay directory",
      f"no --relay: {refused.returncode} {refused.stderr}")


def start(catalog):
    path = T / "bad-catalog.json"
    path.write_text(json.dumps(catalog))
    return subprocess.run([*base_args, "--relay", str(RELAY), "--catalog", str(path)], env=env,
                          capture_output=True, text=True, timeout=30)


good_catalog = json.loads(CATALOG.read_text())
for label, catalog, expect in [
    ("a client whose projects are null and a work type list without Programming",
     {"clients": [{"name": "Acme", "projects": None}], "work_types": [{"id": PM, "name": "Project Management"}]},
     "Project Management"),
    ("a catalog that is a list", [], "JSON object"),
    ("a client that is not an object", {**good_catalog, "clients": ["Acme"]}, "client"),
    ("a project without an id", {**good_catalog, "clients": [{"name": "A", "projects": [{"name": "x"}]}]}, "project"),
]:
    bad = start(catalog)
    check(bad.returncode == 2 and expect in bad.stderr and "Traceback" not in bad.stderr,
          f"{label} is refused at the start with a message", f"{label}: {bad.returncode} {bad.stderr}")

# A previous run's leftovers, and a watch that starts before the server does:
# it must neither end on the old `closed` nor hand out the old request.
(RELAY / "closed").write_text('{"exit": "idle"}')
(RELAY / "server.pid").write_text("1\n")
for leftover in ("closed", "server.pid"):
    os.utime(RELAY / leftover, (time.time() - 3600,) * 2)
(RELAY / "requests.jsonl").write_text(json.dumps({"id": "stale-request", "cmd": "log", "day": "2026-10-13"}) + "\n")
early = subprocess.Popen([sys.executable, APP, "--watch", str(RELAY)], stdout=subprocess.PIPE, text=True)
time.sleep(1.5)
check(early.poll() is None, "a watch started before the server waits for it", f"early watch exited {early.poll()}")

server = subprocess.Popen(
    [*base_args, "--relay", str(RELAY), "--catalog", str(CATALOG), "--project", P1, "--repo", "/repo/a",
     "--relay-timeout", "2"],
    env=env, stdout=subprocess.PIPE, text=True)
base, key = server.stdout.readline().strip().split("/#k=")


def call(path, body=None):
    h = {"X-Worklog-Key": key, **({"Content-Type": "application/json"} if body is not None else {})}
    data = None if body is None else json.dumps(body).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(base + path, data=data, headers=h), timeout=30) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


def tool(*args, stdin=None):
    return subprocess.run([sys.executable, APP, *args], input=stdin, capture_output=True, text=True, timeout=30)


def agent(answer, seen):
    """Play the agent for one request: wait for it, record it, answer it."""
    request = json.loads(tool("--watch", str(RELAY), "--once").stdout.splitlines()[0])
    seen.append(request)
    tool("--answer", str(RELAY), request["id"], stdin=json.dumps(answer))


def apply_with_agent(body, answer):
    seen = []
    thread = threading.Thread(target=agent, args=(answer, seen))
    thread.start()
    result = call("/api/apply", body)
    thread.join()
    return (*result, seen[0])


try:
    check(not (RELAY / "answer-stale.json").exists() and (RELAY / "server.pid").exists(),
          "a start clears the previous run's answers", "stale relay files survived the start")

    code, st = call("/api/state")
    projects = {p["project_id"]: p for p in st.get("projects", [])}
    check(code == 200 and st["service"] == "Workoholic" and st["flag"] == "--workoholic"
          and st["can_update"] is False and st["relayed"] is True and st["project_id"] == P1,
          "state names Workoholic, relayed and without updates", f"state {code}: {st}")
    check(projects.get(P1, {}).get("task_id") == PROG and projects[P1]["label"] == "Acme / Intranet"
          and projects[P2]["loggable"],
          "every catalog project is loggable under the Programming work type", f"projects {st.get('projects')}")

    code, ent = call(f"/api/entries?project={P1}")
    check(code == 200 and [(e["id"], e["hours"], e["notes"]) for e in ent] == [(E1, 2, "old work")],
          "entries are the project's Programming entries, minutes as hours", f"entries {code}: {ent}")

    code, res = call("/api/apply", {"project_id": P1, "date": "2026-10-14", "hours": 3, "notes": "x", "entry_id": E1})
    check(code == 400 and "cannot be changed" in res["error"], "an update is refused", f"update got {code}: {res}")
    code, res = call("/api/apply", {"project_id": P1, "date": "2026-10-14", "hours": 1, "notes": "x", "entry_id": None})
    check(code == 409, "a create on a day that already has an entry is refused", f"duplicate create got {code}: {res}")
    code, res = call("/api/apply", {"project_id": P1, "date": "2026-10-15", "hours": 1, "notes": " ", "entry_id": None})
    check(code == 400, "a create without a description is refused", f"empty notes got {code}: {res}")
    check((RELAY / "requests.jsonl").read_text() == "", "none of the refusals reached the agent", "a refused write was relayed")

    code, res, req = apply_with_agent(
        {"project_id": P1, "date": "2026-10-15", "hours": 1.5, "notes": "theme\nmore", "entry_id": None},
        {"entry_id": NEW1.upper()})
    check(code == 200 and res["action"] == "created" and res["entry"]["id"] == NEW1,
          "a create waits for the agent and returns the new entry", f"create {code}: {res}")
    check(req["cmd"] == "log" and req["day"] == "2026-10-15" and req["duration"] == "1:30" and req["project_id"] == P1
          and req["work_type_id"] == PROG and req["description"] == "theme\nmore" and req["expect_entry_ids"] == []
          and req["idempotency_key"],
          "the request carries day, H:MM, project, work type, notes and an idempotency key", f"request {req}")
    row = next((r for r in json.loads(BATCH.read_text()) if r["date"] == "2026-10-15"), {})
    code, ent = call(f"/api/entries?project={P1}")
    check(row.get("entry_id") == NEW1 and NEW1 in [e["id"] for e in ent],
          "the entry is written back to the batch and shown without another read", f"row {row} entries {ent}")

    code, res, req = apply_with_agent(
        {"project_id": P1, "date": "2026-10-13", "hours": 2, "notes": "y", "entry_id": None},
        {"error": "2026-10-13 already holds an entry", "day_entries": [entry(E9, "2026-10-13", 45, P1, PROG, "by hand")]})
    code2, ent = call(f"/api/entries?project={P1}")
    check(code == 502 and "already holds" in res["error"] and (E9, 0.75) in [(e["id"], e["hours"]) for e in ent],
          "the agent's refusal reaches the page and its fresh listing replaces the day", f"refusal {code}: {res} entries {ent}")
    code2, other = call(f"/api/entries?project={P2}")
    check(sorted(e["id"] for e in other) == [E3, E4],
          "a listing of the request's project leaves the other projects' entries of that day", f"other project {other}")

    body = {"project_id": P1, "date": "2026-10-14", "hours": 1, "notes": "late", "entry_id": None, "new": True}
    code, res = call("/api/apply", body)
    check(code == 502 and "did not answer" in res["error"], "a send nobody answers times out", f"timeout got {code}: {res}")
    code, res = call("/api/apply", body)
    check(code == 409 and "still waiting" in res["error"], "the same day cannot be sent again while that send is open",
          f"second send got {code}: {res}")
    pending = json.loads(tool("--watch", str(RELAY), "--once").stdout.splitlines()[0])
    check(pending["description"] == "late" and pending["expect_entry_ids"] == [E1],
          "a later watch hands out the unanswered request", f"pending {pending}")

    bad = [tool("--answer", str(RELAY), "nope", stdin='{"entry_id": "%s"}' % NEW2),
           tool("--answer", str(RELAY), pending["id"], stdin='{"entry_id": "12"}'),
           tool("--answer", str(RELAY), pending["id"], stdin='{"error": ""}'),
           tool("--answer", str(RELAY), pending["id"], stdin="not json")]
    check(all(b.returncode != 0 for b in bad), "an answer for an unknown request or without a valid result is refused",
          f"bad answers exited {[b.returncode for b in bad]}")
    good = tool("--answer", str(RELAY), pending["id"], stdin=json.dumps({"entry_id": NEW2}))
    twice = tool("--answer", str(RELAY), pending["id"], stdin=json.dumps({"entry_id": NEW2}))
    code, ent = call(f"/api/entries?project={P1}")
    check(good.returncode == 0 and twice.returncode != 0 and NEW2 in [e["id"] for e in ent],
          "a late answer is taken once and shows on the next read", f"late answer {good.returncode}/{twice.returncode}: {ent}")
    # The page gave up on that send and still shows only E1: the same click
    # again must not log the day a second time.
    code, res = call("/api/apply", {**body, "shown": [E1]})
    check(code == 409 and NEW2 in res["error"], "a resend from a page that has not shown the late entry is refused",
          f"stale resend got {code}: {res}")
    code, res = call("/api/apply", {**body, "shown": "x"})
    check(code == 400, "a malformed shown list is refused", f"bad shown got {code}: {res}")
    check(sum(1 for r in (RELAY / "requests.jsonl").read_text().splitlines() if '"late"' in r) == 1,
          "neither of them reached the agent", "a stale resend was relayed")

    # An answer that comes when no request reads the relay is picked up by the heartbeat.
    body3 = {"project_id": P2, "date": "2026-10-15", "hours": 0.5, "notes": "quiet", "entry_id": None, "shown": []}
    code, res = call("/api/apply", body3)
    quiet = json.loads(tool("--watch", str(RELAY), "--once").stdout.splitlines()[0])
    tool("--answer", str(RELAY), quiet["id"], stdin=json.dumps({"entry_id": NEW3}))
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and not any(r.get("entry_id") == NEW3 for r in json.loads(BATCH.read_text())):
        time.sleep(0.3)
    rows = {r.get("entry_id"): r for r in json.loads(BATCH.read_text())}
    check(code == 502 and rows.get(NEW3, {}).get("hours") == 0.5 and rows[NEW3]["project_id"] == P2,
          "a late answer is written back to the batch without a page request", f"quiet send {code}, rows {rows}")

    code, _ = call("/api/project", {"project_id": P2})
    check(code == 200 and json.loads(PROJECTS.read_text()) == {"/repo/a": P2},
          "choosing a project remembers it for the repo", f"project got {code}")

    watcher = subprocess.Popen([sys.executable, APP, "--watch", str(RELAY)], stdout=subprocess.PIPE, text=True)
    code, _ = call("/api/done", {})
    out, _ = watcher.communicate(timeout=20)
    check(code == 200 and json.loads(out) == {"exit": "done"},
          "done ends the watch with the server's exit", f"done {code}, watch printed {out!r}")
    server.wait(timeout=20)
    lines = [json.loads(line) for line in server.stdout.read().splitlines()]
    check([(l["entry_id"], l.get("late", False)) for l in lines if "entry_id" in l]
          == [(NEW1, False), (NEW2, True), (NEW3, True)] and lines[-1] == {"exit": "done"},
          "stdout reports every entry, the late ones marked, before the exit line", f"stdout {lines}")
    out, _ = early.communicate(timeout=20)
    early_lines = [json.loads(line) for line in out.splitlines()]
    check(early_lines[-1] == {"exit": "done"} and "stale-request" not in [l.get("id") for l in early_lines]
          and pending["id"] in [l.get("id") for l in early_lines],
          "the early watch served this run's requests only and ended with it", f"early watch printed {early_lines}")
    check(not (RELAY / "server.pid").exists(), "the server removes its heartbeat on exit", "server.pid survived the exit")
    gone = tool("--watch", str(RELAY))
    check(gone.returncode == 0 and json.loads(gone.stdout) == {"exit": "done"},
          "a watch on a finished server ends by itself", f"watch {gone.stdout!r}")
finally:
    for proc in (server, early):
        if proc.poll() is None:
            proc.kill()

raise SystemExit(1 if fails else 0)
