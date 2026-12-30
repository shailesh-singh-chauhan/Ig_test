import argparse,asyncio,json
from .service import discover
from .config import PILOT
from .database import MediaRepository
from .quality import assess
async def run_search(a):print(json.dumps(await discover(a.query,None if a.media_type=="both" else a.media_type,a.per_provider),indent=2,ensure_ascii=False))
async def run_pilot(a):
 out=[]
 for country,code in PILOT:out.append(await discover(country+" travel destinations",None,a.per_provider))
 print(json.dumps({"pilot_countries":len(PILOT),"results":out},indent=2,ensure_ascii=False))
def audit(a):
 items=MediaRepository().search("",limit=10000);print(json.dumps({"total":len(items),"review":sum(x.rights_status.value=="review" for x in items),"approved":sum(x.rights_status.value=="approved" for x in items),"production_eligible":sum(assess(x)["production_eligible"] for x in items)},indent=2))
def main():
 p=argparse.ArgumentParser();s=p.add_subparsers(dest="cmd",required=True);q=s.add_parser("search");q.add_argument("--query",required=True);q.add_argument("--media-type",choices=["photo","video","both"],default="both");q.add_argument("--per-provider",type=int,default=10);q.set_defaults(func=lambda a:asyncio.run(run_search(a)));d=s.add_parser("discover-pilot");d.add_argument("--per-provider",type=int,default=3);d.set_defaults(func=lambda a:asyncio.run(run_pilot(a)));z=s.add_parser("audit");z.set_defaults(func=audit);a=p.parse_args();a.func(a)
if __name__=="__main__":main()
