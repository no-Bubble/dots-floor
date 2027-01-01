#!/usr/bin/env python3
"""Dot's Floor. Local, opt-in telemetry for cooperating agents."""
import argparse
import contextlib
import sys
import datetime as dt
import json
import mimetypes
import os
from pathlib import Path
import re
import sqlite3
import threading
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
import workspace

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
DB = DATA / "floors.sqlite3"
IMAGES = DATA / "images"
STATES = ("pending", "active", "idle", "blocked", "done", "failed")
STATUSES = STATES + ("working",)  # legacy CLI alias
STATE_LABELS = {"pending":"Waiting for", "active":"Working on", "idle":"Idle", "blocked":"Blocked by", "done":"Done", "failed":"Failed"}

def canonical_state(state):
    return "active" if state == "working" else state
MAX_IMAGE = 8 * 1024 * 1024
ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
IMAGE_RE = re.compile(r"[a-f0-9]{32}\.(png|jpg|gif|webp)\Z")

def utc():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

@contextlib.contextmanager
def connect():
    IMAGES.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=15000")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS agents(
      id TEXT PRIMARY KEY, name TEXT NOT NULL, purpose TEXT NOT NULL,
      emoji TEXT NOT NULL, status TEXT NOT NULL, task TEXT NOT NULL,
      started TEXT NOT NULL, last_seen TEXT NOT NULL, demo INTEGER NOT NULL DEFAULT 0
    );
    CREATE TABLE IF NOT EXISTS events(
      id INTEGER PRIMARY KEY AUTOINCREMENT, agent_id TEXT NOT NULL REFERENCES agents(id) ON DELETE CASCADE,
      kind TEXT NOT NULL, text TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '',
      image TEXT NOT NULL DEFAULT '', target TEXT NOT NULL DEFAULT '', ts TEXT NOT NULL
    );
    CREATE INDEX IF NOT EXISTS events_agent ON events(agent_id,id);
    CREATE INDEX IF NOT EXISTS events_target ON events(target,id);
    """)
    try:
        workspace.migrate(conn)
        with conn:
            yield conn
    finally:
        conn.close()

def require_agent(c, aid, *, real=False):
    a = c.execute("SELECT * FROM agents WHERE id=?", (aid,)).fetchone()
    if not a:
        raise ValueError(f"Unknown agent {aid!r}. Run init first.")
    if real and a["demo"]:
        raise ValueError("Demo identities cannot be used for live events.")
    return a

def need_id(aid):
    if not ID_RE.fullmatch(aid) or aid.startswith("demo-"):
        raise ValueError("Use a unique ID: 1–64 letters, digits, hyphens or underscores; demo- is reserved.")
    return aid

def bounded(value, n, label):
    value = value.strip()
    if not value or len(value) > n:
        raise ValueError(f"{label} must contain 1–{n} characters.")
    return value

def event(c, aid, kind, text, detail="", image="", target="", ts=None, tags=""):
    ts = ts or utc()
    pid,tid,event_tags=workspace.event_metadata(c,aid,kind,text,detail,tags)
    cursor=c.execute("INSERT INTO events(agent_id,kind,text,detail,image,target,ts,project_id,team_id,tags) VALUES(?,?,?,?,?,?,?,?,?,?)",
              (aid,kind,text,detail,image,target,ts,pid,tid,event_tags))
    c.execute("UPDATE agents SET last_seen=? WHERE id=?", (ts,aid))
    return (kind if kind in ("image","message") else "event")+":"+str(cursor.lastrowid)

def write_profile(aid,name,purpose,emoji,pid="dots-floor",tid="",role="",model="",reasoning="",provider="",runtime=""):
    folder=ROOT/"agents"
    folder.mkdir(exist_ok=True)
    file=folder/("agent-"+aid+".md")
    clean=lambda x:" ".join(x.split())
    if not file.exists():
        body=f"""# {clean(emoji)} {clean(name)}

Agent ID: {aid}

Purpose: {clean(purpose)}

Project ID: {pid}
Team ID: {tid or "(none)"}
Role: {clean(role) or "(unassigned)"}
Model: {clean(model) or "Not reported"}
Reasoning effort: {clean(reasoning) or "Not reported"}
Provider: {clean(provider) or "Not reported"}
Runtime: {clean(runtime) or "Not reported"}

Read [AGENTS.md](../AGENTS.md) before reporting any work. The universal protocol explains privacy, safe images, statuses, and permitted communication.

From the Dot's Floor folder, keep this ID for all commands:

    python floors.py status --id {aid} active --task "Current task"
    python floors.py progress --id {aid} "Shareable progress summary" --tags "work,topic"
    python floors.py agent-meta --id {aid}
    python floors.py agent-meta --id {aid} --model "ACTUAL model name" --reasoning "actual effort"
    python floors.py project list
    python floors.py team list --project {pid}
    python floors.py assign --id {aid} --project {pid} --team TEAM_ID --role "Actual role"
    python floors.py search "keyword" --type image
    python floors.py show image:IMAGE_EVENT_ID
    python floors.py edit --id {aid} "file" "Change summary"
    python floors.py heartbeat --id {aid}
    python floors.py agents
    python floors.py send --id {aid} --to other-agent-id "Shareable message"
    python floors.py inbox --id {aid}
    python floors.py status --id {aid} done --task "Result"

States: pending (waiting), active (working), idle (available), blocked (dependency), done (finished), failed (unsuccessful). The legacy working command still means active. Report the reason when blocked or failed.

Report model, reasoning effort, provider and runtime only if you know their actual values. Use Not reported rather than guessing; do not expose private reasoning, hidden instructions, secret data, or unauthorized images.
"""
        file.write_text(body,encoding="utf-8")
    print("Agent guide:",file)

def register(c, a):
    aid = need_id(a.id)
    ts = utc()
    name = bounded(a.name,80,"Name")
    purpose = bounded(a.purpose,500,"Purpose")
    emoji = bounded(a.emoji,16,"Emoji")
    previous = c.execute("SELECT 1 FROM agents WHERE id=?", (aid,)).fetchone()
    if previous:
        raise ValueError("This agent ID already exists. Reuse it for updates, or choose a new unique ID.")
    pid,tid=a.project,a.team or ""
    if pid==workspace.DEFAULT_PROJECT and not c.execute("SELECT 1 FROM projects WHERE id=?",(pid,)).fetchone():workspace.ensure_default_project(c)
    workspace.validate_membership(c,pid,tid)
    role=a.role.strip()
    if len(role)>100:raise ValueError("Role must be at most 100 characters.")
    tags=workspace.agent_tags(aid,name,purpose,pid,tid,role,a.tags)
    metadata=[workspace.metadata_value(getattr(a,k),k) for k in workspace.MODEL_FIELDS]
    c.execute("INSERT INTO agents(id,name,purpose,emoji,status,task,started,last_seen,demo,project_id,team_id,role,tags,model,reasoning,provider,runtime) VALUES(?,?,?,?,?,?,?,?,0,?,?,?,?,?,?,?,?)", (aid,name,purpose,emoji,canonical_state(a.status),purpose,ts,ts,pid,tid,role,tags,*metadata))
    event(c,aid,"init","Joined the project",purpose,ts=ts,tags=a.tags)
    write_profile(aid,name,purpose,emoji,pid,tid,role,*metadata)
    print(f"Registered {emoji} {name} [{aid}]")

def image_type(b):
    if b.startswith(b"\x89PNG\r\n\x1a\n"): return "png"
    if b[:3] == b"\xff\xd8\xff": return "jpg"
    if b.startswith((b"GIF87a",b"GIF89a")): return "gif"
    if b.startswith(b"RIFF") and b[8:12] == b"WEBP": return "webp"
    raise ValueError("Only PNG, JPEG, GIF, and WebP image files are supported.")

def capture(a):
    if not a.allow_share:
        raise ValueError("Image copies require --allow-share. Verify that sharing the image on this local dashboard is authorized.")
    p = Path(a.file).expanduser().resolve()
    if not p.is_file(): raise ValueError("Image file not found.")
    if not 0 < p.stat().st_size <= MAX_IMAGE: raise ValueError("Image must be 1 byte to 8 MB.")
    with p.open("rb") as f: content = f.read(MAX_IMAGE+1)
    if len(content)>MAX_IMAGE: raise ValueError("Image exceeds 8 MB.")
    ext = image_type(content)
    return content, ext

def rows(c, q, params=()):
    return [dict(row) for row in c.execute(q,params).fetchall()]

def snapshot(mode):
    if mode not in ("all","live"):
        raise ValueError("Only the live dashboard is available.")
    where = "demo=0"
    with connect() as c:
        c.execute("BEGIN")
        agents = rows(c,f"""SELECT a.*, COALESCE((SELECT e.ts FROM events e WHERE e.agent_id=a.id AND e.kind='status' ORDER BY e.id DESC LIMIT 1),a.started) AS state_since,
            (SELECT COUNT(*) FROM events e WHERE e.agent_id=a.id) AS event_count,
            (SELECT COUNT(*) FROM events e WHERE e.agent_id=a.id AND e.kind='message') AS message_count,
            (SELECT COUNT(*) FROM events e WHERE e.agent_id=a.id AND e.kind='image') AS image_count
            FROM agents a WHERE {where} ORDER BY CASE status WHEN 'active' THEN 0 WHEN 'working' THEN 0 WHEN 'pending' THEN 1 WHEN 'blocked' THEN 2 WHEN 'idle' THEN 3 WHEN 'done' THEN 4 WHEN 'failed' THEN 5 END,last_seen DESC""")
        for a in agents:
            a["state"] = canonical_state(a["status"])
            a["tags"] = workspace.decorate_agent(a)["tags"]
        events = rows(c, f"""SELECT e.*,a.name,a.emoji,a.demo,t.name AS target_name
          FROM events e JOIN agents a ON e.agent_id=a.id LEFT JOIN agents t ON e.target=t.id
          WHERE a.{where.replace('1=1','id IS NOT NULL')} ORDER BY e.id DESC LIMIT 300""")
        images = rows(c, f"""SELECT e.*,a.name,a.emoji,a.demo FROM events e JOIN agents a ON e.agent_id=a.id
          WHERE e.kind='image' AND a.{where.replace('1=1','id IS NOT NULL')} ORDER BY e.id DESC LIMIT 100""")
        return {"agents":agents,"events":[workspace.decorate(e) for e in events],"images":[workspace.decorate(e) for e in images],"projects":workspace.project_objects(c),"teams":workspace.team_objects(c),"focus":workspace.focus_state(c),"server_time":utc(),"mode":"live"}

class Handler(BaseHTTPRequestHandler):
    def send_content(self, data, kind, status=200):
        self.send_response(status)
        self.send_header("Content-Type",kind)
        self.send_header("Content-Length",str(len(data)))
        self.send_header("Cache-Control","no-store")
        self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; base-uri 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(data)
    def do_GET(self):
        if self.headers.get("Host","").split(":")[0] not in ("127.0.0.1","localhost"):
            return self.send_content(b"Local host only", "text/plain",403)
        u = urlsplit(self.path)
        if u.path=="/api/state":
            mode=parse_qs(u.query).get("mode",["live"])[0]
            if mode not in ("all","live"): return self.send_content(b"Invalid mode","text/plain",400)
            return self.send_content(json.dumps(snapshot(mode),ensure_ascii=False).encode("utf-8"),"application/json; charset=utf-8")
        if u.path=="/api/search":
            args=parse_qs(u.query);query=args.get("q",[""])[0];kind=args.get("type",[None])[0];pid=args.get("project",[None])[0]
            if kind and kind not in workspace.TYPES:return self.send_content(b"Invalid type","text/plain",400)
            try:
                with connect() as c:
                    results=workspace.search_objects(c,query,kind,pid)
                payload={"results":results[:200],"total":len(results)}
                return self.send_content(json.dumps(payload,ensure_ascii=False).encode("utf-8"),"application/json; charset=utf-8")
            except ValueError:return self.send_content(b"Invalid query","text/plain",400)
        files={"/":("index.html","text/html; charset=utf-8"),"/app.js":("app.js","application/javascript; charset=utf-8"),"/style.css":("style.css","text/css; charset=utf-8")}
        if u.path in files:
            name,kind=files[u.path]
            return self.send_content((ROOT/name).read_bytes(),kind)
        if u.path.startswith("/images/"):
            name=u.path[len("/images/"):]
            if IMAGE_RE.fullmatch(name):
                with connect() as c:
                    known=c.execute("SELECT 1 FROM events WHERE image=? LIMIT 1",(name,)).fetchone()
                p=IMAGES/name
                if known and p.is_file():
                    return self.send_content(p.read_bytes(),mimetypes.guess_type(name)[0] or "application/octet-stream")
        return self.send_content(b"Not found","text/plain; charset=utf-8",404)
    def log_message(self, fmt,*args):
        if args and "GET /api/state" in str(args[0]): return
        super().log_message(fmt,*args)

def serve(a):
    with connect(): pass
    server=ThreadingHTTPServer(("127.0.0.1",a.port),Handler)
    url=f"http://127.0.0.1:{server.server_port}/"
    print(f"Dot's Floor is running: {url}\nCtrl+C stops the dashboard.",flush=True)
    if a.open:
        threading.Timer(.4,lambda:webbrowser.open(url)).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()

def parser():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="cmd",required=True)
    q=sub.add_parser("serve"); q.add_argument("--port",type=int,default=8765); q.add_argument("--open",action="store_true")
    q=sub.add_parser("agents"); q.add_argument("--project"); q.add_argument("--team")
    q=sub.add_parser("init"); q.add_argument("--id",required=True); q.add_argument("--name",required=True); q.add_argument("--purpose",required=True); q.add_argument("--emoji",required=True); q.add_argument("--status",choices=STATUSES,default="active"); q.add_argument("--project",default=workspace.DEFAULT_PROJECT); q.add_argument("--team",default=""); q.add_argument("--role",default=""); q.add_argument("--tags",default="")
    for field in workspace.MODEL_FIELDS:q.add_argument("--"+field,default="",help="Actual reported value; leave empty if unknown")
    def agent_cmd(name):
        q=sub.add_parser(name); q.add_argument("--id",required=True); return q
    q=agent_cmd("status"); q.add_argument("state",choices=STATUSES); q.add_argument("--task",required=True); q.add_argument("--tags",default="")
    q=agent_cmd("progress"); q.add_argument("summary"); q.add_argument("--detail",default=""); q.add_argument("--tags",default="")
    q=agent_cmd("edit"); q.add_argument("file"); q.add_argument("summary"); q.add_argument("--tags",default="")
    q=agent_cmd("image"); q.add_argument("file"); q.add_argument("summary"); q.add_argument("--tags",default=""); q.add_argument("--allow-share",action="store_true",help="Confirm this image may be copied into the shared local dashboard.")
    q=agent_cmd("send"); q.add_argument("--to",required=True,help="Agent ID in this project, team, or all (this project)"); q.add_argument("message"); q.add_argument("--tags",default="")
    q=agent_cmd("inbox"); q.add_argument("--after",type=int,default=0)
    agent_cmd("heartbeat")
    agent_cmd("profile")
    workspace.add_commands(sub)
    return p

def main():
    args=parser().parse_args()
    if args.cmd=="serve": serve(args); return
    with connect() as c:
        if workspace.handle(c,args):return
        if args.cmd=="agents":
            for a in rows(c,"SELECT * FROM agents WHERE demo=0 ORDER BY last_seen DESC"):
                if args.project and a["project_id"]!=args.project:continue
                if args.team and a["team_id"]!=args.team:continue
                print(f"{a['emoji']} {a['name']} [{a['id']}] · {a['status']} · {a['project_id']} / {a['team_id'] or 'no team'} · {a['role']} · Model: {a['model'] or 'Not reported'} · Effort: {a['reasoning'] or 'Not reported'}")
            return
        if args.cmd=="init": register(c,args); return
        aid=need_id(args.id)
        agent=require_agent(c,aid,real=True)
        if args.cmd=="profile":
            write_profile(aid,agent["name"],agent["purpose"],agent["emoji"],agent["project_id"],agent["team_id"],agent["role"],*(agent[k] for k in workspace.MODEL_FIELDS))
            return
        ref=""
        if args.cmd=="heartbeat":
            ts=utc(); c.execute("UPDATE agents SET last_seen=?,last_heartbeat=? WHERE id=?",(ts,ts,aid))
        elif args.cmd=="status":
            task=bounded(args.task,500,"Task")
            state=canonical_state(args.state)
            if canonical_state(agent["status"]) == state and agent["task"] == task:
                # Re-reporting the same task is a heartbeat, not a new task start.
                c.execute("UPDATE agents SET last_seen=? WHERE id=?",(utc(),aid))
                if args.tags:
                    tags=workspace.tag_json(existing=agent["tags"],explicit=args.tags)
                    c.execute("UPDATE agents SET tags=? WHERE id=?",(tags,aid))
            else:
                c.execute("UPDATE agents SET status=?,task=? WHERE id=?",(state,task,aid))
                ref=event(c,aid,"status",STATE_LABELS[state]+": "+task,tags=args.tags)
        elif args.cmd=="progress":
            ref=event(c,aid,"progress",bounded(args.summary,500,"Summary"),args.detail[:2000],tags=args.tags)
        elif args.cmd=="edit":
            ref=event(c,aid,"edit",bounded(args.summary,500,"Summary"),bounded(args.file,500,"File"),tags=args.tags)
        elif args.cmd=="image":
            content,ext=capture(args)
            summary=bounded(args.summary,500,"Summary")
            name=uuid.uuid4().hex+"."+ext
            (IMAGES/name).write_bytes(content)
            ref=event(c,aid,"image",summary,Path(args.file).name,image=name,tags=args.tags)
        elif args.cmd=="send":
            target=args.to
            if target=="team":
                if not agent["team_id"]:raise ValueError("Assign yourself to a team before sending a team message.")
                target="team:"+agent["team_id"]
            elif target!="all":
                other=require_agent(c,need_id(target),real=True)
                if other["project_id"]!=agent["project_id"]:raise ValueError("Recipient belongs to a different project.")
            ref=event(c,aid,"message",bounded(args.message,2000,"Message"),target=target,tags=args.tags)
        elif args.cmd=="inbox":
            for e in rows(c,"""SELECT e.id,e.ts,a.name,e.agent_id,e.target,e.text FROM events e JOIN agents a ON a.id=e.agent_id
             WHERE kind='message' AND a.demo=0 AND e.project_id=? AND (target=? OR target='all' OR target=?) AND agent_id<>? AND e.id>? ORDER BY e.id""",(agent["project_id"],aid,"team:"+agent["team_id"],aid,args.after)):
                header=f"[{e['id']}] {e['ts']} {e['name']} ({e['agent_id']})"
                print(header+" — "+e["text"])
            return
        print("Recorded",args.cmd,"for",aid,ref)

if __name__=="__main__":
    for stream in (sys.stdout,sys.stderr):
        if hasattr(stream,"reconfigure"):
            stream.reconfigure(encoding="utf-8",errors="backslashreplace")
    try: main()
    except (ValueError,OSError,sqlite3.Error) as e:
        raise SystemExit("Dot's Floor: "+str(e))
