from pathlib import Path
import os
DATA_DIR=Path(os.getenv("MEDIA_DATA_DIR","./data/media_intelligence"))
DATABASE_URL=os.getenv("MEDIA_DATABASE_URL",f"sqlite:///{(DATA_DIR/'media.db').as_posix()}")
USER_AGENT=os.getenv("MEDIA_USER_AGENT","CHALAIN-GHOOMNE-media-library/0.1 (configure contact email)")
UNSPLASH_KEY=os.getenv("UNSPLASH_ACCESS_KEY",""); PIXABAY_KEY=os.getenv("PIXABAY_API_KEY",""); PEXELS_KEY=os.getenv("PEXELS_API_KEY","")
TIMEOUT=float(os.getenv("MEDIA_REQUEST_TIMEOUT","20"))
MIN_WIDTH=int(os.getenv("MEDIA_MIN_IMAGE_WIDTH","1200")); MIN_HEIGHT=int(os.getenv("MEDIA_MIN_IMAGE_HEIGHT","675"))
PILOT=[("India","IN"),("Switzerland","CH"),("Italy","IT"),("France","FR"),("Norway","NO"),("Iceland","IS"),("Japan","JP"),("Indonesia","ID"),("New Zealand","NZ"),("Thailand","TH")]
