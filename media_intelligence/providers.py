"""Official API connectors. No scraping or unlicensed fallback."""
import httpx
from .config import UNSPLASH_KEY,PIXABAY_KEY,PEXELS_KEY,TIMEOUT,USER_AGENT

async def unsplash(q,n):
 if not UNSPLASH_KEY:return []
 async with httpx.AsyncClient(timeout=TIMEOUT) as c:
  r=await c.get("https://api.unsplash.com/search/photos",params={"query":q,"per_page":min(n,30),"content_filter":"high"},headers={"Authorization":f"Client-ID {UNSPLASH_KEY}"});r.raise_for_status();data=r.json()
 out=[]
 for x in data.get("results",[]):
  u=x.get("user",{});l=x.get("links",{});urls=x.get("urls",{})
  out.append(dict(provider="unsplash",provider_asset_id=x["id"],media_type="photo",title=x.get("alt_description") or x.get("description") or q,source_url=urls.get("regular") or l.get("html"),preview_url=urls.get("small"),creator_name=u.get("name"),creator_url=u.get("links",{}).get("html"),attribution_text=f"Photo by {u.get('name','Unknown')} on Unsplash",license_id="Unsplash License; verify current API terms",license_url="https://unsplash.com/license",provider_terms_url="https://unsplash.com/documentation",width=x.get("width"),height=x.get("height"),raw_metadata={"download_location":l.get("download_location"),"html_url":l.get("html")}))
 return out

async def pixabay(q,n,kind):
 if not PIXABAY_KEY:return []
 endpoint="https://pixabay.com/api/videos/" if kind=="video" else "https://pixabay.com/api/"
 async with httpx.AsyncClient(timeout=TIMEOUT) as c:r=await c.get(endpoint,params={"key":PIXABAY_KEY,"q":q,"per_page":min(n,50),"safesearch":"true"});r.raise_for_status();data=r.json()
 out=[]
 for x in data.get("hits",[]):
  v=x.get("videos",{});best=v.get("large") or v.get("medium") or v.get("small") or {}
  out.append(dict(provider="pixabay",provider_asset_id=str(x.get("id")),media_type=kind,title=x.get("tags") or q,source_url=(best.get("url") if kind=="video" else x.get("largeImageURL")) or x.get("pageURL"),preview_url=best.get("thumbnail") if kind=="video" else x.get("webformatURL"),creator_name=x.get("user"),attribution_text=f"Media by {x.get('user','Unknown')} on Pixabay",license_id="Pixabay Content License; verify current terms",license_url="https://pixabay.com/service/license-summary/",provider_terms_url="https://pixabay.com/api/docs/",width=x.get("imageWidth") or best.get("width"),height=x.get("imageHeight") or best.get("height"),duration_seconds=x.get("duration"),raw_metadata={"page_url":x.get("pageURL"),"tags":x.get("tags")}))
 return out

async def pexels(q,n,kind):
 if not PEXELS_KEY:return []
 endpoint="https://api.pexels.com/v1/search" if kind=="photo" else "https://api.pexels.com/videos/search"
 async with httpx.AsyncClient(timeout=TIMEOUT) as c:r=await c.get(endpoint,params={"query":q,"per_page":min(n,30)},headers={"Authorization":PEXELS_KEY});r.raise_for_status();data=r.json()
 out=[]
 for x in data.get("photos" if kind=="photo" else "videos",[]):
  fs=x.get("video_files",[]);best=max(fs,key=lambda z:z.get("width",0)*z.get("height",0),default={});name=x.get("photographer") or x.get("user",{}).get("name")
  out.append(dict(provider="pexels",provider_asset_id=str(x.get("id")),media_type=kind,title=x.get("alt") or q,source_url=x.get("url") or best.get("link"),preview_url=x.get("src",{}).get("medium") or x.get("image"),creator_name=name,creator_url=x.get("photographer_url"),attribution_text=f"Media by {name or 'Unknown'} on Pexels",license_id="Pexels License; verify current terms",license_url="https://www.pexels.com/license/",provider_terms_url="https://www.pexels.com/api/documentation/",width=x.get("width") or best.get("width"),height=x.get("height") or best.get("height"),duration_seconds=x.get("duration"),raw_metadata=x))
 return out

async def wikimedia(q,n,kind):
 async with httpx.AsyncClient(timeout=TIMEOUT,headers={"User-Agent":USER_AGENT}) as c:
  p={"action":"query","format":"json","generator":"mediasearch","gsrsearch":q,"gsrnamespace":6,"gsrlimit":min(n,30),"prop":"imageinfo","iiprop":"url|size|extmetadata"};r=await c.get("https://commons.wikimedia.org/w/api.php",params=p);r.raise_for_status();data=r.json()
 out=[]
 for x in (data.get("query") or {}).get("pages",{}).values():
  i=(x.get("imageinfo") or [{}])[0];meta=i.get("extmetadata") or {};mime=i.get("mime","");video=mime.startswith("video/")
  if (kind=="video")!=video:continue
  def val(k):return (meta.get(k) or {}).get("value")
  creator=val("Artist") or val("Credit") or "Unknown";lic=val("LicenseShortName")
  out.append(dict(provider="wikimedia",provider_asset_id=x.get("title"),media_type="video" if video else "photo",title=x.get("title",""),description=val("ImageDescription") or "",source_url=i.get("url"),preview_url=i.get("thumburl") or i.get("url"),creator_name=creator,attribution_text=f"{creator}; {lic or 'licence unspecified'}",license_id=lic,license_url=val("LicenseUrl"),provider_terms_url="https://commons.wikimedia.org/wiki/Commons:Reusing_content_outside_Wikimedia",width=i.get("width"),height=i.get("height"),raw_metadata={"extmetadata":meta,"mime":mime}))
 return out

async def search_all(q,kind=None,n=10):
 import asyncio
 jobs=[]
 for media_kind in ([kind] if kind in ("photo","video") else ["photo","video"]):
  jobs.extend([unsplash(q,n) if media_kind=="photo" else _empty(),pixabay(q,n,media_kind),pexels(q,n,media_kind),wikimedia(q,n,media_kind)])
 results=await asyncio.gather(*jobs,return_exceptions=True);items=[];errors=[]
 for r in results:
  if isinstance(r,Exception):errors.append(f"{type(r).__name__}: {r}")
  else:items.extend(r)
 return items,errors
async def _empty():return []
