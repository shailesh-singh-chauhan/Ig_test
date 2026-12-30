from fastapi import FastAPI,HTTPException
from ..database import MediaRepository
from ..models import SearchRequest,VerificationRequest,UsageRequest
from ..service import discover,get_asset,verify
from ..destinations import resolve
app=FastAPI(title="CHALAIN GHOOMNE Media Intelligence",version="0.1.0");repo=MediaRepository()
@app.get("/health")
def health():return {"status":"ok","service":"media-intelligence"}
@app.get("/search")
async def search(q:str,media_type:str="both",per_provider:int=10):return await discover(q,None if media_type=="both" else media_type,per_provider)
@app.get("/assets/{asset_id}")
def details(asset_id:str):
 a=get_asset(asset_id)
 if not a:raise HTTPException(404,"Asset not found")
 return a.model_dump(mode="json")
@app.post("/assets/{asset_id}/verify")
def verify_route(asset_id:str,request:VerificationRequest):
 try:return verify(asset_id,request.rights_status,request.authenticity_status,request.notes,request.evidence)
 except KeyError:raise HTTPException(404,"Asset not found")
@app.post("/assets/{asset_id}/usage")
def usage(asset_id:str,request:UsageRequest):
 a=get_asset(asset_id)
 if not a:raise HTTPException(404,"Asset not found")
 if a.rights_status.value!="approved":raise HTTPException(409,"Asset is not rights-approved")
 return {"usage_id":repo.usage(asset_id,request.production_id,request.platform,request.published_url,request.notes)}
@app.get("/destinations/search")
async def destinations(q:str):return await resolve(q)
@app.post("/discovery/run")
async def discovery(request:SearchRequest):return await discover(request.query,request.media_type.value if request.media_type else None,request.per_provider)
