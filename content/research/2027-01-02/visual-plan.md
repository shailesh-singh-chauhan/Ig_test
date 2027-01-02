# Visual plan: January calendar Reels (2027-01-02)

Written by Team Lead in the visual-director role. Story Shorts use owner media only when `quality >= 4` (`MIN_OWN_QUALITY` in the storyteller). Anything lower is dropped automatically, so only quality 4-5 owner items were picked.

## Honesty rules applied
- The only owner photo with snow on the ground that can be used is `m_0c800081b4` (Kufri-area snow point, **March 2019**). It appears once, in the Shimla Reel, on the geography beat anchored to "कुफरी". Nothing on screen says it shows January or this season. The description and caption say it is from March 2019.
- All Chopta/Chandrashila owner photos are from September 2026 (green, no snow on the trail). None is used on a snow or trail beat. The one owner photo in the Tungnath Reel is `m_60ed93a7b3` (temple entrance, Sept 2026). It sits on the CTA words "कपाट खुलने", so it shows the temple in its open season. The description and caption say it is from Sept 2026.
- Rann and Uttarayan have no owner media, so they use licensed stock only, with concrete queries. No AI images in any of the four Reels.
- Shimla hook "शिमला में बर्फ नहीं मिली?" uses `m_9a988ee65e` (Christ Church on the Ridge, overcast, no snow). The stock fallback is "Shimla Ridge Christ Church", not a snow query, so the picture matches the line.

## Per Reel
| Reel | Owner media | Route map | Key stock queries |
|---|---|---|---|
| 20270102 Uttarayan | none | none | Ahmedabad kite festival sky; International Kite Festival Ahmedabad; Sabarmati Riverfront Ahmedabad; Ahmedabad rooftop kite flying Uttarayan; Ahmedabad old city pol houses; kite string spool manja |
| 20270103 Shimla snow | m_9a988ee65e (hook), m_0c800081b4 (Kufri, March 2019), m_b0929e47bd (Shimla town, tip) | Shimla > Kufri > Narkanda | Narkanda snow; Narkanda snowfall; snow clearing highway Himachal; Himachal mountain road snow |
| 20270104 White Rann | none | Bhuj > Dhordo | Rann of Kutch white desert full moon; Rann Utsav tent city Dhordo; White Rann night moon; White Rann sunset |
| 20270105 Tungnath | m_60ed93a7b3 (temple in Sept, CTA only) | none (the trail is not a road) | Tungnath temple snow; Tungnath trek snow trail; Chandrashila snow summit; Chopta snow road; microspikes snow boots |

## Risks for the render QA
- The stock APIs and map tiles are blocked in this local session, so the silent previews show text cards in place of stock. The real picks happen in GitHub Actions. When reviewing the MP4s, check that the "Tungnath temple snow" / "Chopta snow road" picks really show Tungnath/Chopta and not some other Himalayan temple or road. Reject the Reel in the Sheet if a generic shot is presented as a named place.
- Thumbnail frame ideas: kite Reel, a kites-over-rooftops frame; Shimla, the Narkanda snow stock; Rann, the full-moon salt flat; Tungnath, the snow-covered temple stock.
- Motion candidates: none needed (stock video is preferred for Shorts).
