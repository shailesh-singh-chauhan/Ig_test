"""Pydantic schemas shared by the planner and the generator (structured outputs)."""
from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, Field


class TopicIdea(BaseModel):
    slug: str = Field(description="short-kebab-case id, e.g. spiti-4-days-12k")
    title: str = Field(description="Working title / hook of the carousel")
    pillar: str = Field(description="One of the pillar keys from brand.yaml")
    why_now: str = Field(description="One sentence: why this topic this week (season, trend, gap)")
    angle: str = Field(description="What makes this post different from the generic version")
    photo_query: str = Field(description="2-4 word English stock-photo search, e.g. 'Spiti valley monastery'")


class WeeklyPlan(BaseModel):
    week_of: str
    summary: str = Field(description="2-3 sentences: what the trend data says and how this week's mix responds")
    topics: List[TopicIdea]


class Slide(BaseModel):
    kind: Literal["cover", "content", "cta", "photo"] = Field(
        description="cover/content/cta are text slides (cover and cta may have a background image); "
                    "'photo' is a full-bleed picture with a short caption: needs photo_id or ai_image_prompt")
    title: str = Field(description="Max ~8 words. Cover: the hook. Content: the point. CTA: the ask.")
    body: Optional[str] = Field(default=None, description="1-3 short sentences, or empty for cover")
    bullets: List[str] = Field(default_factory=list, description="0-4 bullets, each max ~12 words")
    tag: Optional[str] = Field(default=None, description="Small label top-left, e.g. 'DAY 2', 'COST', 'TIP'")
    photo_id: Optional[str] = Field(default=None, description="id of one of the owner's own photos (m_...) from the MEDIA LIBRARY; background for cover/cta/photo slides. Only use a photo whose location matches what the slide says")
    ai_image_prompt: Optional[str] = Field(default=None, description="ONLY for things that cannot be photographed (route map, packing flat-lay, concept): what the illustration shows. Never a realistic view of a real place, never people. Gets an 'AI illustration' badge")
    stock_query: Optional[str] = Field(default=None, description="styled/gallery layouts: when there is no own photo, a concrete licensed-stock search for exactly this place, e.g. 'Christ Church Shimla Ridge' (the best match for the style's colours is picked and credited)")
    photo_id_2: Optional[str] = Field(default=None, description="diptych slides: the second (lower) photo")
    stock_query_2: Optional[str] = Field(default=None, description="diptych slides: stock search for the second photo")


class Carousel(BaseModel):
    slug: str
    pillar: str
    hook: str = Field(description="The cover headline (also the first line of the caption)")
    slides: List[Slide]
    caption: str = Field(description="Instagram caption WITHOUT hashtags. Hook line, line break, value, soft CTA. Max 1500 chars.")
    hashtags: List[str] = Field(description="Hashtags with '#', mix of 3 big, 8 medium, rest niche/location")
    alt_text: str = Field(description="One sentence accessibility description of the carousel")
    photo_query: str
    fact_check_notes: str = Field(description="Any numbers/claims the reviewer should double-check before publishing")
    layout: Literal["guide", "gallery", "styled"] = Field(
        default="guide",
        description="guide = text slides with photos (tips, costs, itineraries). gallery = photo-led: split-panel "
                    "cover with the place name in big letters, then full-bleed graded photos with only a tiny "
                    "location label; all the information goes in the caption. Use gallery only when the library "
                    "has 7+ good (quality >= 4) photos of the place. styled = a trend style from config/styles (set `style`)")
    style: Optional[str] = Field(default=None, description="styled layout: slug of a style in config/styles/ (python run.py style-list)")
    cover_word: Optional[str] = Field(default=None, description="gallery: 4-8 letters spread across the cover panels, e.g. SHIMLA")
    cover_words: List[str] = Field(default_factory=list, description="gallery: optional small word under each cover letter (same count as letters), e.g. ['winter','mall road','ridge','snow','sunset','2 din']")
    cover_photo_ids: List[str] = Field(default_factory=list, description="split-letter covers: one own photo per cover letter (different from each other)")
    cover_stock_queries: List[str] = Field(default_factory=list, description="split-letter covers: stock searches for letters with no own photo")


class ShortScene(BaseModel):
    voiceover: str = Field(description="What the narrator says in this scene: 1-2 short spoken sentences, max ~35 words. Write it the way it should sound.")
    onscreen: Optional[str] = Field(default=None, description="Headline shown at the top during this scene, max 40 chars, e.g. 'Day 2: Kalpa to Tabo'")
    tag: Optional[str] = Field(default=None, description="Small label above the headline, max 14 chars, e.g. 'COST', 'DAY 1', 'SKIP THIS'")
    media_id: Optional[str] = Field(default=None, description="id of the owner's own clip or photo (m_...) from the MEDIA LIBRARY for this scene's background. Preferred over stock")
    media_start: Optional[float] = Field(default=None, description="for own video clips: second to start from (use a best_segments start)")
    ai_image_prompt: Optional[str] = Field(default=None, description="ONLY for things that can't be filmed (map, concept); never a realistic view of a real place or people")
    broll_query: Optional[str] = Field(default=None, description="2-5 word English stock-video search, fallback when no own media fits, e.g. 'mountain road india'")


class ShortScript(BaseModel):
    slug: str
    pillar: str
    title: str = Field(description="YouTube title, max 90 chars: specific and curious, never a false promise")
    scenes: List[ShortScene] = Field(description="4-9 scenes. Scene 1 is the hook: max 15 words, spoken in under 3 seconds")
    yt_description: str = Field(description="YouTube description: 2-5 lines of extra value, no hashtags")
    tags: List[str] = Field(description="8-15 YouTube keyword tags without '#'")
    hashtags: List[str] = Field(description="3-5 hashtags with '#', used on both platforms")
    ig_caption: str = Field(description="Instagram Reel caption without hashtags, max 1000 chars")
    fact_check_notes: str = Field(description="Numbers or claims the owner should double-check")
    related_post: Optional[str] = Field(default=None, description="id of the carousel this Short is based on, if any")
    instagram_only: bool = Field(default=False, description="scenic Reel made from a photo: post as an Instagram Reel only, not as a YouTube Short")


# ------------------------------------------------------------------ Story videos (Shorts + long YouTube)
BeatRole = Literal["hook", "promise", "setup", "journey", "detail", "tension", "payoff", "tip", "recap", "cta"]


class Visual(BaseModel):
    """One picture idea for a beat. Give exactly one source; the editor falls back down the list."""
    media_id: Optional[str] = Field(default=None, description="owner's own clip/photo (m_...) from the MEDIA LIBRARY: always first choice")
    query: Optional[str] = Field(default=None, description="licensed stock search, 2-5 concrete English words: 'Kaza monastery snow', not 'beautiful place'")
    ai_image_prompt: Optional[str] = Field(default=None, description="only for maps/concepts a camera can't show; never a realistic real place or people")
    prefer: Literal["video", "photo", "any"] = "video"
    route: Optional[List[str]] = Field(default=None, description="animated route map: 2-8 stops in travel order, e.g. ['Shimla', 'Reckong Peo', 'Kaza'] (add the state if a name is ambiguous: 'Rampur, Himachal Pradesh'). Use for journey/itinerary beats")
    route_mode: Literal["road", "train", "flight"] = Field(default="road", description="how the route is travelled (road = real road line)")
    anchor: Optional[str] = Field(default=None, description="exact words from this beat's narration; the cut to this visual lands as they are spoken")


class Beat(BaseModel):
    role: BeatRole = Field(description="hook=first seconds; promise=what viewer gets; setup/journey/detail/tension/payoff=story; tip; recap; cta=last")
    chapter: Optional[str] = Field(default=None, description="long videos: chapter title (max 40 chars); consecutive beats share it; becomes a YouTube chapter")
    narration: str = Field(description="spoken words, written for the ear")
    onscreen: Optional[str] = Field(default=None, description="headline (Short) or lower-third (long), max 40 chars")
    tag: Optional[str] = Field(default=None, description="small label, max 14 chars, e.g. DAY 2, COST")
    emphasis: List[str] = Field(default_factory=list, description="1-3 words from the narration to cut on and highlight (numbers, place names)")
    visuals: List[Visual] = Field(default_factory=list, description="1-4 visuals in story order; more shots than visuals -> alternates of the same idea")
    energy: Literal["low", "mid", "high"] = Field(default="mid", description="pace: high = faster cuts, low = lingering shots")


class Story(BaseModel):
    slug: str
    format: Literal["short", "long"] = Field(description="short = 9:16 Reel/Short <= 58 s; long = 16:9 YouTube video 6-12 min")
    title: str = Field(description="YouTube title, max 90 chars")
    logline: str = Field(description="one sentence: who it's for and what they walk away with")
    beats: List[Beat]
    music: Optional[str] = Field(default=None, description="file name in media/music/ (royalty-free track you own the rights to), or omit")
    yt_description: str
    tags: List[str]
    hashtags: List[str]
    ig_caption: Optional[str] = None
    thumbnail_text: Optional[str] = Field(default=None, description="cover headline for both formats: 2-5 big words, concise and curiosity-led; do not repeat the title, e.g. 'SPITI FOR ₹12K'")
    fact_check_notes: str = ""
    related_post: Optional[str] = None


# ---------------------------------------------------------------- seasonal calendar (self-updating)
class SeasonEntry(BaseModel):
    place: str = Field(description="destination or event, e.g. 'Rann of Kutch' or 'Hornbill Festival, Kohima'")
    why: str = Field(description="one line: why this month (weather window, festival, snow, bloom, migration...)")
    window: Optional[str] = Field(default=None, description="exact dates or range if known, e.g. '1-10 Dec 2026' or 'mid-Dec to Feb'")
    kind: Literal["weather", "festival", "event", "wildlife", "snow", "bloom", "season_open"] = "weather"
    confidence: Literal["high", "medium", "low"] = Field(default="medium", description="low if the date was not verified this year")


class SeasonCalendar(BaseModel):
    updated: str = Field(description="ISO date of this refresh")
    months: dict[str, List[SeasonEntry]] = Field(description="keys Jan..Dec; refresh at least the next 3 months, 6-12 entries each")
    notes: str = Field(default="", description="what changed and what was dropped, one paragraph")
