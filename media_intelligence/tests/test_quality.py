from io import BytesIO
from PIL import Image
from media_intelligence.quality import image_quality
def test_image_quality_dimensions():
 b=BytesIO();Image.new("RGB",(1600,900)).save(b,format="JPEG");r=image_quality(b.getvalue());assert r["valid"] and r["width"]==1600 and r["height"]==900
