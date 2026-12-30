from media_intelligence.database import MediaRepository
from media_intelligence.models import MediaAsset,MediaType,RightsStatus,AuthenticityStatus
from media_intelligence.quality import assess,fingerprint

def sample(**kw):
 d=dict(asset_id="CG-TEST",provider="demo",provider_asset_id="1",media_type=MediaType.photo,title="Lake Brienz",source_url="https://example.org/a.jpg",creator_name="Creator",license_id="CC BY 4.0",license_url="https://creativecommons.org/licenses/by/4.0/",rights_status=RightsStatus.approved,authenticity_status=AuthenticityStatus.verified,width=3000,height=2000);d.update(kw);return MediaAsset(**d)
def test_db_roundtrip_and_search(tmp_path):
 r=MediaRepository(tmp_path/"test.db");r.upsert(sample());assert r.get("CG-TEST").title=="Lake Brienz";assert len(r.search("Brienz",approved=True))==1
def test_duplicate_upsert(tmp_path):
 r=MediaRepository(tmp_path/"test.db");r.upsert(sample());r.upsert(sample(title="Renamed"));assert len(r.search(""))==1
def test_review_assets_blocked():assert not assess(sample(rights_status=RightsStatus.review))["production_eligible"]
def test_missing_licence_flagged():assert "licence metadata incomplete" in assess(sample(license_id=None,license_url=None))["technical_issues"]
def test_fingerprint_stable():assert fingerprint(b"abc")==fingerprint(b"abc")
