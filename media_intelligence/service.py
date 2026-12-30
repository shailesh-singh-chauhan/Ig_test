import hashlib
from .database import MediaRepository
from .models import MediaAsset,RightsStatus,AuthenticityStatus
from .providers import search_all
from .quality import assess
repo=MediaRepository()
def make_asset(x):
 provider=x["provider"];vid=str(x.get("provider_asset_id") or x.get("source_url") or "");aid="CG-"+hashlib.sha256(f"{provider}:{vid}".encode()).hexdigest()[:16].upper()
 return MediaAsset(asset_id=aid,provider=provider,provider_asset_id=vid,media_type=x.get("media_type","photo"),title=str(x.get("title") or "Untitled")[:500],description=str(x.get("description") or "")[:3000],source_url=x.get("source_url") or "https://invalid.example/missing",preview_url=x.get("preview_url"),creator_name=x.get("creator_name"),creator_url=x.get("creator_url"),attribution_text=x.get("attribution_text"),license_id=x.get("license_id"),license_url=x.get("license_url"),provider_terms_url=x.get("provider_terms_url"),width=x.get("width"),height=x.get("height"),duration_seconds=x.get("duration_seconds"),raw_metadata=x.get("raw_metadata") or {})
async def discover(q,kind=None,n=10):
 raw,errors=await search_all(q,kind,n);assets=[]
 for x in raw:
  a=make_asset(x);old=repo.by_provider(a.provider,a.provider_asset_id)
  if old:a.rights_status=old.rights_status;a.authenticity_status=old.authenticity_status;a.authenticity_evidence=old.authenticity_evidence
  repo.upsert(a);assets.append(a.model_dump(mode="json"))
 return {"query":q,"found":len(assets),"assets":assets,"provider_errors":errors}
def get_asset(aid):return repo.get(aid)
def verify(aid,rights=None,auth=None,notes="",evidence=None):
 a=repo.get(aid)
 if not a:raise KeyError(aid)
 if rights:a.rights_status=rights
 if auth:a.authenticity_status=auth
 a.rights_notes=notes or a.rights_notes;a.authenticity_evidence.extend(evidence or []);repo.update(a)
 return {"asset":a.model_dump(mode="json"),"assessment":assess(a)}
def rank(q,limit=20):return [{"asset":a.model_dump(mode="json"),"assessment":assess(a)} for a in repo.search(q,approved=True,limit=limit) if assess(a)["production_eligible"]]
