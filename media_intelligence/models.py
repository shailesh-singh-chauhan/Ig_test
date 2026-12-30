from datetime import datetime,timezone
from enum import Enum
from pydantic import BaseModel,Field
class MediaType(str,Enum): photo="photo"; video="video"
class RightsStatus(str,Enum): review="review"; approved="approved"; rejected="rejected"
class AuthenticityStatus(str,Enum): verified="verified"; probable="probable"; unverified="unverified"; rejected="rejected"
class MediaAsset(BaseModel):
 asset_id:str; provider:str; provider_asset_id:str; media_type:MediaType; title:str=""; description:str=""; source_url:str; preview_url:str|None=None
 creator_name:str|None=None; creator_url:str|None=None; attribution_text:str|None=None; license_id:str|None=None; license_url:str|None=None; provider_terms_url:str|None=None
 rights_status:RightsStatus=RightsStatus.review; rights_notes:str|None=None; destination_id:str|None=None; destination_name:str|None=None; country:str|None=None
 latitude:float|None=None; longitude:float|None=None; width:int|None=None; height:int|None=None; duration_seconds:float|None=None; orientation:str|None=None
 authenticity_status:AuthenticityStatus=AuthenticityStatus.unverified; authenticity_evidence:list[str]=Field(default_factory=list); quality_score:float|None=None; perceptual_hash:str|None=None
 tags:list[str]=Field(default_factory=list); raw_metadata:dict=Field(default_factory=dict); discovered_at:datetime=Field(default_factory=lambda:datetime.now(timezone.utc))
class SearchRequest(BaseModel): query:str=Field(min_length=2,max_length=240); media_type:MediaType|None=None; per_provider:int=Field(default=10,ge=1,le=30)
class VerificationRequest(BaseModel): rights_status:RightsStatus|None=None; authenticity_status:AuthenticityStatus|None=None; notes:str=""; evidence:list[str]=Field(default_factory=list)
class UsageRequest(BaseModel): production_id:str; platform:str; published_url:str|None=None; notes:str|None=None
