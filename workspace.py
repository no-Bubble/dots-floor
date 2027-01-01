"""Project, team, tagging, search and local dashboard focus protocol."""
import datetime as dt
import json
import re
import shlex

DEFAULT_PROJECT="dots-floor"
ID=re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}\Z")
STOP={"a","an","and","are","as","at","be","by","can","for","from","have","i","in","into","is","it","me","my","of","on","or","please","show","that","the","this","to","up","was","were","with","you","your","added","actual","using","new"}
TYPES=("project","team","agent","event","image","message")

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

def rows(c,sql,params=()):
    return [dict(r) for r in c.execute(sql,params)]

def need_id(value):
    if not ID.fullmatch(value or "") or value.lower().startswith("demo-"):
        raise ValueError("ID must be 1–64 letters, numbers, underscores or hyphens; demo- is reserved.")
    return value

def clean(value,maxlen,label):
    value=(value or "").strip()
    if not value or len(value)>maxlen:raise ValueError(f"{label} must contain 1–{maxlen} characters.")
    return value

def normalize_tag(value):
    return re.sub(r"[^\w-]+","-",str(value).strip().lower()).strip("-_")[:48]

def explicit_tags(value):
    if not value:return []
    values=value if isinstance(value,list) else str(value).split(",")
    return [t for t in (normalize_tag(v.lstrip("#")) for v in values) if t][:30]

def decode_tags(value):
    if isinstance(value,list):return [t for t in (normalize_tag(str(v).lstrip("#")) for v in value) if t][:60]
    try:return decode_tags(json.loads(value or "[]"))
    except (ValueError,TypeError):return []

def tags_for(*parts, text="", existing=(), explicit=""):
    words=[normalize_tag(w) for w in re.findall(r"[\w-]{3,}",text.lower()) if w not in STOP][:12]
    tags=[]
    for t in [*decode_tags(existing),*(normalize_tag(v) for v in parts if v),*words,*explicit_tags(explicit)]:
        if t and t not in tags:tags.append(t)
    return tags[:60]

def tag_json(*parts,**kw):
    return json.dumps(tags_for(*parts,**kw),ensure_ascii=False)

def decorate(row):
    row=dict(row)
    row["tags"]=decode_tags(row.get("tags",[]))
    return row

MODEL_FIELDS=("model","reasoning","provider","runtime")
MODEL_LIMITS={"model":120,"reasoning":50,"provider":80,"runtime":120}

def metadata_value(value,field):
    value=" ".join((value or "").split()).strip()
    if value.casefold() in ("not reported","unknown","unspecified",""):return ""
    if len(value)>MODEL_LIMITS[field]:raise ValueError(f"{field} must be at most {MODEL_LIMITS[field]} characters.")
    return value

def decorate_agent(row):
    a=decorate(row)
    known=[a.get(k,"") for k in MODEL_FIELDS if a.get(k,"")]
    a["tags"]=tags_for(*known,existing=a["tags"])
    return a

def migrate(c):
    if c.execute("PRAGMA user_version").fetchone()[0]>=3:return
    c.execute("BEGIN IMMEDIATE")
    try:
        version=c.execute("PRAGMA user_version").fetchone()[0]
        if version>=3:
            c.commit();return
        if version<2:
            c.execute("""CREATE TABLE IF NOT EXISTS projects(
                id TEXT PRIMARY KEY, name TEXT NOT NULL, description TEXT NOT NULL,
                tags TEXT NOT NULL DEFAULT '[]', created TEXT NOT NULL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS teams(
                id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
                name TEXT NOT NULL, description TEXT NOT NULL,
                tags TEXT NOT NULL DEFAULT '[]', created TEXT NOT NULL)""")
            c.execute("""CREATE TABLE IF NOT EXISTS focus(
                singleton INTEGER PRIMARY KEY CHECK(singleton=1), revision INTEGER NOT NULL,
                ref TEXT NOT NULL, updated TEXT NOT NULL)""")
            if c.execute("SELECT 1 FROM agents WHERE demo=0 LIMIT 1").fetchone():
                ensure_default_project(c)
            for table,columns in (("agents",(("project_id",f"TEXT NOT NULL DEFAULT '{DEFAULT_PROJECT}'"),("team_id","TEXT NOT NULL DEFAULT ''"),("role","TEXT NOT NULL DEFAULT ''"),("tags","TEXT NOT NULL DEFAULT '[]'"))),
                                  ("events",(("project_id",f"TEXT NOT NULL DEFAULT '{DEFAULT_PROJECT}'"),("team_id","TEXT NOT NULL DEFAULT ''"),("tags","TEXT NOT NULL DEFAULT '[]'")))):
                existing={r[1] for r in c.execute(f"PRAGMA table_info({table})")}
                for name,definition in columns:
                    if name not in existing:c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
            c.execute("CREATE INDEX IF NOT EXISTS agents_project_team ON agents(project_id,team_id)")
            c.execute("CREATE INDEX IF NOT EXISTS events_project_team ON events(project_id,team_id,id)")
            for a in rows(c,"SELECT * FROM agents WHERE demo=0"):
                c.execute("UPDATE agents SET tags=? WHERE id=?",(tag_json("agent",a["id"],a["project_id"],a["team_id"],a["role"],text=a["name"]+" "+a["purpose"],existing=a["tags"]),a["id"]))
            for e in rows(c,"SELECT e.*,a.name FROM events e JOIN agents a ON e.agent_id=a.id WHERE a.demo=0"):
                c.execute("UPDATE events SET tags=? WHERE id=?",(tag_json(e["kind"],e["agent_id"],e["project_id"],e["team_id"],text=e["text"]+" "+e["detail"],existing=e["tags"]),e["id"]))
        existing={r[1] for r in c.execute("PRAGMA table_info(agents)")}
        for name in (*MODEL_FIELDS,"last_heartbeat"):
            if name not in existing:c.execute(f"ALTER TABLE agents ADD COLUMN {name} TEXT NOT NULL DEFAULT ''")
        c.execute("PRAGMA user_version=3")
        c.commit()
    except Exception:
        c.rollback();raise

def ensure_default_project(c):
    c.execute("INSERT OR IGNORE INTO projects VALUES(?,?,?,?,?)",(DEFAULT_PROJECT,"Dot's Floor","Local agent dashboard and its development history.",tag_json("project",DEFAULT_PROJECT,text="Dot's Floor local agent dashboard"),now()))

def get_project(c,pid):
    p=c.execute("SELECT * FROM projects WHERE id=?",(pid,)).fetchone()
    if not p:raise ValueError(f"Unknown project {pid!r}. Run project list or project create.")
    return p

def get_team(c,tid,pid=None):
    t=c.execute("SELECT * FROM teams WHERE id=?",(tid,)).fetchone()
    if not t:raise ValueError(f"Unknown team {tid!r}. Run team list or team create.")
    if pid and t["project_id"]!=pid:raise ValueError("Team belongs to a different project.")
    return t

def validate_membership(c,pid,tid):
    get_project(c,need_id(pid))
    if tid:get_team(c,need_id(tid),pid)

def agent_tags(aid,name,purpose,pid,tid,role,explicit="",existing=()):
    return tag_json("agent",aid,pid,tid,role,text=name+" "+purpose,existing=existing,explicit=explicit)

def event_metadata(c,aid,kind,text,detail,explicit=""):
    a=c.execute("SELECT project_id,team_id,role,name FROM agents WHERE id=?",(aid,)).fetchone()
    if not a:raise ValueError("Unknown agent.")
    pid,tid=a["project_id"],a["team_id"]
    tags=tag_json(kind,pid,tid,aid,a["role"],text=text+" "+detail,explicit=explicit)
    return pid,tid,tags

def project_objects(c):
    return [decorate(r) for r in rows(c,"SELECT * FROM projects ORDER BY name,id")]

def team_objects(c):
    return [decorate(r) for r in rows(c,"SELECT * FROM teams ORDER BY name,id")]

def base_object(kind,id,title,desc,tags,project_id,team_id="",agent_id="",data=None):
    return {"ref":f"{kind}:{id}","type":kind,"id":str(id),"title":title,"description":desc or "",
            "tags":decode_tags(tags),"project_id":project_id,"team_id":team_id or "","agent_id":agent_id or "","data":data or {}}

def all_objects(c):
    out=[]
    projects=project_objects(c);teams=team_objects(c)
    for p in projects:out.append(base_object("project",p["id"],p["name"],p["description"],p["tags"],p["id"],data=p))
    for t in teams:out.append(base_object("team",t["id"],t["name"],t["description"],t["tags"],t["project_id"],t["id"],data=t))
    for a0 in rows(c,"SELECT * FROM agents WHERE demo=0"):
        a=decorate_agent(a0)
        reported=" · ".join(a[k] for k in MODEL_FIELDS if a.get(k))
        out.append(base_object("agent",a["id"],a["name"]," · ".join(v for v in [a["purpose"],a["role"],a["task"],reported] if v),a["tags"],a["project_id"],a["team_id"],a["id"],a))
    for e0 in rows(c,"""SELECT e.*,a.name,a.emoji,t.name AS target_name
        FROM events e JOIN agents a ON a.id=e.agent_id LEFT JOIN agents t ON t.id=e.target
        WHERE a.demo=0 ORDER BY e.id DESC"""):
        e=decorate(e0)
        kind=e["kind"] if e["kind"] in ("image","message") else "event"
        out.append(base_object(kind,e["id"],e["text"],e["detail"] or e["kind"],e["tags"],e["project_id"],e["team_id"],e["agent_id"],e))
    return out

def type_matches(obj,kind):
    return not kind or obj["type"]==kind or (kind=="event" and obj["type"] in ("image","message"))

def exact_object(objects,ref):
    if ":" not in ref:return None
    kind,ident=ref.split(":",1)
    for o in objects:
        if o["id"]==ident and type_matches(o,kind) and kind in TYPES:return o
    return None

def search_objects(c,query="",kind=None,project=None,limit=None):
    query=(query or "").strip()
    if len(query)>300:raise ValueError("Search query may be at most 300 characters.")
    objects=all_objects(c)
    exact=exact_object(objects,query)
    if exact and type_matches(exact,kind) and (not project or exact["project_id"]==project):
        return [exact]
    try:parts=shlex.split(query)
    except ValueError:parts=query.split()
    required_tags=[normalize_tag(x[4:] if x.startswith("tag:") else x[1:]) for x in parts if x.startswith(("#","tag:"))]
    terms=[x.casefold() for x in parts if not x.startswith(("#","tag:")) and x.casefold() not in STOP]
    pnames={p["id"]:p["name"] for p in project_objects(c)}
    tnames={t["id"]:t["name"] for t in team_objects(c)}
    found=[]
    for o in objects:
        if not type_matches(o,kind) or (project and o["project_id"]!=project):continue
        if not all(t in o["tags"] for t in required_tags):continue
        fields=" ".join([o["ref"],o["title"],o["description"],o["type"],o["project_id"],o["team_id"],o["agent_id"],pnames.get(o["project_id"],""),tnames.get(o["team_id"],""),str(o["data"].get("name","")),str(o["data"].get("kind",""))," ".join(o["tags"])]).casefold()
        if not all(t in fields for t in terms):continue
        score=sum(5 if t in o["title"].casefold() else 2 if t in o["tags"] else 1 for t in terms)
        if query.casefold()==o["title"].casefold():score+=20
        found.append((score,o))
    found.sort(key=lambda pair:pair[0],reverse=True)
    records=[o for _,o in found]
    return records[:limit] if limit is not None else records

def focus_state(c):
    f=c.execute("SELECT revision,ref,updated FROM focus WHERE singleton=1").fetchone()
    if not f:return None
    obj=exact_object(all_objects(c),f["ref"])
    return {"revision":f["revision"],"ref":f["ref"],"updated":f["updated"],"object":obj} if obj else None

def print_results(results):
    for o in results[:40]:
        print(f"{o['ref']} | {o['title']} | project={o['project_id']}"+(f" team={o['team_id']}" if o["team_id"] else "")+" | tags: "+", ".join(o["tags"][:10]))
    if len(results)>40:print(f"... {len(results)-40} more. Refine the query.")

def create_project(c,a):
    pid=need_id(a.id);name=clean(a.name,100,"Project name");desc=clean(a.description or name,500,"Description")
    if c.execute("SELECT 1 FROM projects WHERE id=?",(pid,)).fetchone():raise ValueError("Project ID already exists.")
    c.execute("INSERT INTO projects VALUES(?,?,?,?,?)",(pid,name,desc,tag_json("project",pid,text=name+" "+desc,explicit=a.tags),now()))
    print("Created project",pid)

def create_team(c,a):
    pid=need_id(a.project);get_project(c,pid);tid=need_id(a.id);name=clean(a.name,100,"Team name");desc=clean(a.description or name,500,"Description")
    if c.execute("SELECT 1 FROM teams WHERE id=?",(tid,)).fetchone():raise ValueError("Team ID already exists.")
    c.execute("INSERT INTO teams VALUES(?,?,?,?,?,?)",(tid,pid,name,desc,tag_json("team",pid,tid,text=name+" "+desc,explicit=a.tags),now()))
    print("Created team",tid,"in",pid)

def assign(c,a):
    aid=need_id(a.id);agent=c.execute("SELECT * FROM agents WHERE id=? AND demo=0",(aid,)).fetchone()
    if not agent:raise ValueError("Unknown live agent.")
    pid=a.project or agent["project_id"]
    tid=("" if a.team=="none" else a.team) if a.team is not None else (agent["team_id"] if pid==agent["project_id"] else "")
    role=(a.role if a.role is not None else agent["role"]).strip()
    if len(role)>100:raise ValueError("Role must be at most 100 characters.")
    validate_membership(c,pid,tid)
    tags=agent_tags(aid,agent["name"],agent["purpose"],pid,tid,role,a.tags,agent["tags"])
    c.execute("UPDATE agents SET project_id=?,team_id=?,role=?,tags=? WHERE id=?",(pid,tid,role,tags,aid))
    print("Assigned",aid,"to",pid,tid or "(no team)",role or "(no role)")

def tag_object(c,target,tags):
    o=exact_object(all_objects(c),target)
    if not o:raise ValueError("Use an existing exact reference such as agent:atlas or image:42.")
    table={"project":"projects","team":"teams","agent":"agents","event":"events","image":"events","message":"events"}[o["type"]]
    result=tag_json(existing=o["tags"],explicit=tags)
    c.execute(f"UPDATE {table} SET tags=? WHERE id=?",(result,o["id"]))
    print("Tagged",o["ref"],", ".join(decode_tags(result)))

def update_agent_metadata(c,a):
    aid=need_id(a.id)
    row=c.execute("SELECT * FROM agents WHERE id=? AND demo=0",(aid,)).fetchone()
    if not row:raise ValueError("Unknown live agent.")
    fields={field:metadata_value(getattr(a,field),field) for field in MODEL_FIELDS if getattr(a,field) is not None}
    for field,value in fields.items():c.execute(f"UPDATE agents SET {field}=? WHERE id=?",(value,aid))
    result=c.execute("SELECT * FROM agents WHERE id=?",(aid,)).fetchone()
    print("Agent metadata",aid,"|"," | ".join(f"{field}: {result[field] or 'Not reported'}" for field in MODEL_FIELDS))

def add_commands(sub):
    p=sub.add_parser("project",help="Create/list real projects");s=p.add_subparsers(dest="action",required=True)
    q=s.add_parser("create");q.add_argument("--id",required=True);q.add_argument("--name",required=True);q.add_argument("--description",default="");q.add_argument("--tags",default="")
    s.add_parser("list")
    p=sub.add_parser("team",help="Create/list teams in projects");s=p.add_subparsers(dest="action",required=True)
    q=s.add_parser("create");q.add_argument("--project",required=True);q.add_argument("--id",required=True);q.add_argument("--name",required=True);q.add_argument("--description",default="");q.add_argument("--tags",default="")
    q=s.add_parser("list");q.add_argument("--project")
    q=sub.add_parser("assign",help="Move an agent into a project/team and set its role");q.add_argument("--id",required=True);q.add_argument("--project");q.add_argument("--team",help="Team ID or none");q.add_argument("--role");q.add_argument("--tags",default="")
    q=sub.add_parser("agent-meta",help="Report or correct actual agent model, reasoning, provider and runtime");q.add_argument("--id",required=True)
    for field in MODEL_FIELDS:q.add_argument("--"+field,help="Actual reported value; use Not reported to clear")
    q=sub.add_parser("tag",help="Tag an exact project/team/agent/event/image/message reference");q.add_argument("target");q.add_argument("--tags",required=True)
    q=sub.add_parser("search",help="Search real project/team/agent/event/image/message records");q.add_argument("query",nargs="?",default="");q.add_argument("--type",choices=TYPES);q.add_argument("--project");q.add_argument("--json",action="store_true")
    for command in ("show","reveal"):
        q=sub.add_parser(command,help="Reveal one exact or uniquely matching object in the local dashboard");q.add_argument("query");q.add_argument("--type",choices=TYPES);q.add_argument("--project")
def handle(c,a):
    if a.cmd=="project":
        if a.action=="create":create_project(c,a)
        else:
            for p in project_objects(c):print(p["id"],"|",p["name"],"| tags:",", ".join(p["tags"]))
    elif a.cmd=="team":
        if a.action=="create":create_team(c,a)
        else:
            for t in team_objects(c):
                if not a.project or a.project==t["project_id"]:print(t["id"],"|",t["name"],"|",t["project_id"])
    elif a.cmd=="assign":assign(c,a)
    elif a.cmd=="agent-meta":update_agent_metadata(c,a)
    elif a.cmd=="tag":tag_object(c,a.target,a.tags)
    elif a.cmd=="search":
        results=search_objects(c,a.query,a.type,a.project)
        if a.json:print(json.dumps(results,ensure_ascii=False))
        elif results:print_results(results)
        else:print("No matching records.")
    elif a.cmd in ("show","reveal"):
        results=search_objects(c,a.query,a.type,a.project)
        if not results:raise ValueError("No matching record. Search first.")
        if len(results)!=1:
            print("Ambiguous query. No dashboard focus changed. Choose an exact reference:")
            print_results(results)
            raise ValueError(f"{len(results)} matches; use show image:<id> or another listed reference.")
        o=results[0]
        c.execute("""INSERT INTO focus(singleton,revision,ref,updated) VALUES(1,1,?,?)
            ON CONFLICT(singleton) DO UPDATE SET revision=focus.revision+1,ref=excluded.ref,updated=excluded.updated""",(o["ref"],now()))
        print("Dashboard reveal:",o["ref"],"|",o["title"])
    else:return False
    return True
