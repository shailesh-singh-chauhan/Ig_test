import json,sqlite3
from pathlib import Path
from .config import DATA_DIR,DATABASE_URL
from .models import MediaAsset
class MediaRepository:
 def __init__(self,path:Path|None=None):
  raw=DATABASE_URL.removeprefix("sqlite:///"); self.path=path or Path(raw); self.path.parent.mkdir(parents=True,exist_ok=True); self.init()
 def connect(self):
  c=sqlite3.connect(self.path); c.row_factory=sqlite3.Row; return c
 def init(self):
  with self.connect() as c:
   c.executescript("""CREATE TABLE IF NOT EXISTS assets(asset_id TEXT PRIMARY KEY,provider TEXT,provider_asset_id TEXT,media_type TEXT,title TEXT,destination_name TEXT,country TEXT,rights_status TEXT,authenticity_status TEXT,quality_score REAL,payload TEXT,UNIQUE(provider,provider_asset_id)); CREATE INDEX IF NOT EXISTS ix_asset_destination ON assets(destination_name,country); CREATE TABLE IF NOT EXISTS usage(id INTEGER PRIMARY KEY,asset_id TEXT,production_id TEXT,platform TEXT,published_url TEXT,notes TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS issues(id INTEGER PRIMARY KEY,asset_id TEXT,issue TEXT,details TEXT,created_at TEXT DEFAULT CURRENT_TIMESTAMP); CREATE TABLE IF NOT EXISTS destinations(destination_id TEXT PRIMARY KEY,payload TEXT);""")
 def upsert(self,a:MediaAsset):
  p=a.model_dump(mode="json")
  with self.connect() as c: c.execute("INSERT INTO assets VALUES(?,?,?,?,?,?,?,?,?,?,?) ON CONFLICT(provider,provider_asset_id) DO UPDATE SET title=excluded.title,payload=excluded.payload,destination_name=excluded.destination_name,country=excluded.country",(a.asset_id,a.provider,a.provider_asset_id,a.media_type.value,a.title,a.destination_name,a.country,a.rights_status.value,a.authenticity_status.value,a.quality_score,json.dumps(p)))
 def get(self,aid):
  with self.connect() as c:r=c.execute("SELECT payload FROM assets WHERE asset_id=?",(aid,)).fetchone()
  return MediaAsset.model_validate_json(r[0]) if r else None
 def by_provider(self,pid,vid):
  with self.connect() as c:r=c.execute("SELECT payload FROM assets WHERE provider=? AND provider_asset_id=?",(pid,vid)).fetchone()
  return MediaAsset.model_validate_json(r[0]) if r else None
 def search(self,q="",kind=None,approved=False,limit=50):
  sql="SELECT payload FROM assets WHERE (lower(title) LIKE ? OR lower(coalesce(destination_name,'')) LIKE ? OR lower(coalesce(country,'')) LIKE ?)"; args=[f"%{q.lower()}%"]*3
  if kind:sql+=" AND media_type=?";args.append(kind)
  if approved:sql+=" AND rights_status='approved'"
  sql+=" ORDER BY coalesce(quality_score,0) DESC LIMIT ?";args.append(limit)
  with self.connect() as c: rows=c.execute(sql,args).fetchall()
  return [MediaAsset.model_validate_json(r[0]) for r in rows]
 def update(self,a):
  with self.connect() as c:c.execute("UPDATE assets SET rights_status=?,authenticity_status=?,quality_score=?,payload=? WHERE asset_id=?",(a.rights_status.value,a.authenticity_status.value,a.quality_score,json.dumps(a.model_dump(mode="json")),a.asset_id))
 def usage(self,aid,pid,platform,url,notes):
  with self.connect() as c:cur=c.execute("INSERT INTO usage(asset_id,production_id,platform,published_url,notes) VALUES(?,?,?,?,?)",(aid,pid,platform,url,notes));return cur.lastrowid
 def issue(self,aid,issue,details):
  with self.connect() as c:cur=c.execute("INSERT INTO issues(asset_id,issue,details) VALUES(?,?,?)",(aid,issue,details));return cur.lastrowid
