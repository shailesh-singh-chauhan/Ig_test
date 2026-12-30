import json
from mcp.server.fastmcp import FastMCP
from ..database import MediaRepository
from ..destinations import resolve
from ..models import RightsStatus,AuthenticityStatus
from ..quality import assess
from ..service import discover,get_asset,verify,rank
mcp=FastMCP("chalain-media-intelligence");repo=MediaRepository()
@mcp.tool()
async def search_media(query:str,media_type:str="both",per_provider:int=10)->str:
 """Search official photo/video APIs and register results for rights review."""
 return json.dumps(await discover(query,None if media_type=="both" else media_type,per_provider),ensure_ascii=False)
@mcp.tool()
def get_asset_details(asset_id:str)->str:
 """Get creator, source, licence and technical metadata."""
 a=get_asset(asset_id);return json.dumps(a.model_dump(mode="json") if a else {"error":"not_found"})
@mcp.tool()
def verify_asset(asset_id:str,rights_status:str="review",authenticity_status:str="unverified",notes:str="",evidence:list[str]|None=None)->str:
 """Record explicit review decisions; never infer rights approval from source alone."""
 return json.dumps(verify(asset_id,RightsStatus(rights_status),AuthenticityStatus(authenticity_status),notes,evidence or []))
@mcp.tool()
def rank_media(query:str,limit:int=20)->str:
 """Return only approved assets with sufficient authenticity evidence."""
 return json.dumps(rank(query,limit),ensure_ascii=False)
@mcp.tool()
def get_attribution(asset_id:str)->str:
 """Return stored creator and licence credit information."""
 a=get_asset(asset_id);return json.dumps({"error":"not_found"} if not a else {"asset_id":asset_id,"attribution":a.attribution_text,"creator":a.creator_name,"creator_url":a.creator_url,"license":a.license_id,"license_url":a.license_url,"provider_terms_url":a.provider_terms_url})
@mcp.tool()
def prepare_media_pack(query:str,limit:int=20)->str:
 """Create a production manifest from approved media; does not download files."""
 items=rank(query,limit);return json.dumps({"query":query,"count":len(items),"assets":items,"note":"Respect source hotlinking, download and attribution terms."},ensure_ascii=False)
@mcp.tool()
def check_asset_rights(asset_id:str)->str:
 """Check rights and authenticity gates before production."""
 a=get_asset(asset_id);return json.dumps({"error":"not_found"} if not a else {"rights_status":a.rights_status.value,"license":a.license_id,"assessment":assess(a)})
@mcp.tool()
def register_asset_usage(asset_id:str,production_id:str,platform:str,published_url:str="",notes:str="")->str:
 """Record approved asset use against a production and platform."""
 a=get_asset(asset_id)
 if not a:return json.dumps({"error":"not_found"})
 if a.rights_status!=RightsStatus.approved:return json.dumps({"error":"asset_not_approved"})
 return json.dumps({"usage_id":repo.usage(asset_id,production_id,platform,published_url or None,notes or None)})
@mcp.tool()
def report_asset_issue(asset_id:str,issue:str,details:str="")->str:
 """Flag a rights, quality, attribution or authenticity issue."""
 if not get_asset(asset_id):return json.dumps({"error":"not_found"})
 return json.dumps({"issue_id":repo.issue(asset_id,issue,details)})
@mcp.tool()
async def search_destinations(query:str)->str:
 """Find OSM and Wikidata destination candidates for later verification."""
 return json.dumps(await resolve(query),ensure_ascii=False)
if __name__=="__main__":mcp.run()
