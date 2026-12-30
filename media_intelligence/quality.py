from hashlib import sha256
from io import BytesIO
from PIL import Image,ImageFilter,UnidentifiedImageError
from .config import MIN_WIDTH,MIN_HEIGHT
from .models import MediaAsset

def fingerprint(data:bytes)->str:return sha256(data).hexdigest()
def image_quality(data:bytes)->dict:
 try:
  im=Image.open(BytesIO(data)).convert("L");w,h=im.size;edge=im.filter(ImageFilter.FIND_EDGES);sharp=float(edge.resize((1,1)).getpixel((0,0)));score=min(100,(min(w*h,3840*2160)/(3840*2160))*65+min(sharp/2,35))
  return {"valid":True,"width":w,"height":h,"sharpness_score":round(sharp,2),"quality_score":round(score,2),"resolution_pass":w>=MIN_WIDTH and h>=MIN_HEIGHT}
 except (UnidentifiedImageError,OSError,ValueError):return {"valid":False,"reason":"unreadable image"}
def assess(a:MediaAsset)->dict:
 issues=[]
 if not a.license_id or not a.license_url:issues.append("licence metadata incomplete")
 if not a.creator_name:issues.append("creator/credit missing")
 if a.width and a.height and (a.width<MIN_WIDTH or a.height<MIN_HEIGHT):issues.append("below minimum dimensions")
 eligible=a.rights_status.value=="approved" and a.authenticity_status.value in ("verified","probable") and not issues
 return {"asset_id":a.asset_id,"technical_issues":issues,"production_eligible":eligible,"authenticity_status":a.authenticity_status.value,"rights_status":a.rights_status.value}
