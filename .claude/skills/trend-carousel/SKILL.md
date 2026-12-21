---
name: trend-carousel
description: Use when the owner asks to check what carousel styles travel creators are using now, to add a new trending carousel style/template, or to make an occasional trend-style carousel with photos from the library or licensed stock ("Hey Claude, check trends for new carousel types and make one").
---

# Trend-style carousels

The pipeline renders any post with `"layout": "styled", "style": "<slug>"` using a style spec in
`config/styles/<slug>.json` (schema: `StyleSpec` in `pipeline/styles.py`). This skill keeps those
styles current and makes the occasional post in one of them. Work in the repo
(`shailesh-singh-chauhan/Ig_test`), `git pull` first.

## 1. Find what's trending (only when asked to check trends, or a style is older than ~6 weeks)

- `python run.py style-list` to see what exists and when each style was updated.
- Up to 8 WebSearch queries for *current* carousel design patterns, e.g. "Instagram carousel design
  trends <month year>", "travel carousel template trend <year>", "photo dump carousel layout",
  "editorial Instagram carousel trend", design/marketing blogs (Later, Hootsuite, Canva, Adobe
  Express, Pinterest Predicts). If the owner sends screenshots of posts they like, study those.
- Record general patterns only: layout, type, colour grade, photo mood, slide rhythm, how much text.
  Never copy a specific creator's photos, words, logo or exact design; never scrape Instagram.
- Keep a style only if you can say why it works (dwell time, saves, shares) and for which topics.

## 2. Turn a trend into a style

Building blocks (in `pipeline/styles.py`):
- covers: `split_letters` (photo strips, one big letter each), `title_overlay` (poster headline on
  a full photo), `framed_magazine` (photo with margins, serif headline)
- slides: `full_bleed`, `framed`, `polaroid`, `diptych` (two photos stacked)
- ctas: `photo_line`, `solid_text`
- grades: `moody_teal_orange`, `warm_film`, `clean_bright`, `cool_blue_hour`, `mono`
  (+ `grade_overrides`: gamma, sat, green, sh, hi, lift, crush, contrast, vignette, grain)
- fonts in `assets/fonts` (Poppins, Anton, Lora, Lora-Italic)
- `palette` ranges decide which photos fit (brightness, saturation, warmth, contrast);
  `prefer_light` words boost matching photos (sunset, blue hour, mist...).

Write `config/styles/<slug>.json` with `summary`, `why_trending`, `sources` (the pages you read),
`use_for`, `avoid`, today's `updated`. Run `python run.py style-validate` until OK. If a trend
truly needs a new block (e.g. a grid collage, a map-pin cover), add it to `pipeline/styles.py`
following the existing functions, test it, and open a pull request for that code instead of
pushing it to main.

## 3. Make the post (occasional: at most one styled post a week)

1. Pick a place/topic useful for trips in the next 2-6 weeks (`python run.py context` shows
   posting slots and recent topics; don't repeat).
2. `python run.py style-pick <slug> --place "<place>"` ranks the owner's photos for the style
   (best colour fit first, near-duplicates removed). Choose 6-9 with rhythm: wide establishing shot,
   detail, people/scale, evening or night, closing shot. Each must really show the place you label.
3. Missing shots: `stock_query` with a concrete place + subject ("Christ Church Shimla Ridge"),
   never generic. Stock is licensed only (Pixabay, Unsplash, Openverse CC0/BY, Wikimedia CC0/BY,
   Pexels); credits are added to the caption automatically. No AI images of real places.
4. Write `content/posts/<YYYYMMDD>-<slug>/post.json` (Carousel schema) with `"layout": "styled"`,
   `"style": "<slug>"`; for `split_letters` covers also `cover_word`, `cover_photo_ids` /
   `cover_stock_queries` (one per letter) and optional `cover_words`. Slide `title` = the short
   label/headline; cover `body` = kicker. Information goes in the caption, in the brand voice
   (Hinglish, no banned words, 0-3 emojis, no hashtags in the caption, exact hashtag count).
5. `python run.py validate <id>` until OK.

## 4. Check your own work before pushing

`python run.py style-preview <id>` renders the slides locally (stock photos need network; if
they can't download here, check the library slides and say so). Read every slide image and fix:
subject or faces cut off, label not matching the photo, cover text unreadable at phone size,
colours inconsistent across slides, two near-identical photos, a weak first slide. Re-render until
it would stop your own scroll. Then delete the rendered files (`slide_*.png`, `story.png`,
`photo_credit.txt` in that post folder): GitHub Actions renders and queues the post after the push.

## 5. Ship

Commit `config/styles/*.json` and the post folder to `main` and push (content only; code via PR).
Report: the trends found (with sources), the style used, the post and its slot, and anything to
check. The post appears in the approval Sheet as pending; nothing posts without approval.
