import httpx
from .config import USER_AGENT,TIMEOUT
async def search_osm(q,limit=8):
 async with httpx.AsyncClient(timeout=TIMEOUT,headers={"User-Agent":USER_AGENT}) as c:r=await c.get("https://nominatim.openstreetmap.org/search",params={"q":q,"format":"jsonv2","addressdetails":1,"limit":min(limit,10)});r.raise_for_status();data=r.json()
 return [{"name":x.get("name") or x.get("display_name"),"display_name":x.get("display_name"),"latitude":float(x["lat"]),"longitude":float(x["lon"]),"osm_type":x.get("osm_type"),"osm_id":str(x.get("osm_id")),"category":x.get("category"),"address":x.get("address",{})} for x in data]
async def search_wikidata(q,limit=8):
 safe=q.replace('"','')
 query='SELECT ?item ?itemLabel ?coord WHERE { ?item rdfs:label ?label. FILTER(LANG(?label)="en") FILTER(CONTAINS(LCASE(?label),LCASE("'+safe+'")) OPTIONAL { ?item wdt:P625 ?coord. } SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } } LIMIT '+str(min(limit,10))
 async with httpx.AsyncClient(timeout=TIMEOUT,headers={"User-Agent":USER_AGENT,"Accept":"application/sparql-results+json"}) as c:r=await c.get("https://query.wikidata.org/sparql",params={"query":query,"format":"json"});r.raise_for_status();rows=r.json().get("results",{}).get("bindings",[])
 return [{"wikidata_uri":x.get("item",{}).get("value"),"name":x.get("itemLabel",{}).get("value"),"coordinate":x.get("coord",{}).get("value")} for x in rows]
async def resolve(q):
 import asyncio
 osm,wd=await asyncio.gather(search_osm(q),search_wikidata(q),return_exceptions=True)
 return {"query":q,"osm_candidates":[] if isinstance(osm,Exception) else osm,"wikidata_candidates":[] if isinstance(wd,Exception) else wd,"verification":"candidate_only"}
