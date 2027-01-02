# QA report: January calendar Reels (2027-01-02)

Pre-render quality gate. Done by Team Lead in the content-quality-reviewer role, after the fact-check (PASS), the language pass and the visual plan. A PASS here means "ready for the GitHub render" only. The owner approves each Reel in the Sheet; nothing here approves or publishes.

## Language pass (hinglish-editor role)
Only language changed; facts stayed the same:
- "शुरू है" became "शुरू हो रहा है"
- "खाड़िया" became "खाडिया"
- "29 दिसंबर को भी" became "अभी 29 दिसंबर को … पर शिमला में"
- "आँखें चुभाती है" became "आँखों में चुभती है"
- "ID" became "आईडी" (narration and on-screen)
- Tungnath trail line split into two short sentences
- Latin beat tags (COST, TIP, ROUTE, ...) replaced with Devanagari tags

Every narration is in Devanagari with no Latin letters. Titles, captions and descriptions are Roman Hinglish. Stock queries and route stops are English.

## Automated checks
| Reel | story-validate | Words | Silent plan (2.6 wps) | Expected with Hindi TTS (~2.3 wps + gaps) |
|---|---|---|---|---|
| 20270102-uttarayan-2027-kite-dates-ahmedabad | OK, 6 beats | 100 | 39.4 s | ~44-46 s |
| 20270103-shimla-kufri-narkanda-snow-kahan | OK, 6 beats | 99 | 39.0 s | ~44-46 s |
| 20270104-white-rann-full-moon-3-checks | OK, 6 beats | 97 | 38.3 s | ~43-45 s |
| 20270105-tungnath-january-kapat-band-trek | OK, 6 beats | 99 | 39.0 s | ~44-46 s |

All four are under the 55 s cap. Other checks:
- Banned phrases: none.
- No emojis anywhere.
- 5 hashtags each.
- Hooks are 10-13 words.
- Every anchor and emphasis word appears exactly in its beat's narration (the validator checks this).

The silent previews showed cards for the stock shots because stock APIs and map tiles are blocked here. Preview files were deleted and are not committed.

## Rubric (0-2 each; 11/14 needed to pass)
| Reel | Hook | Utility | Accuracy | Originality | Visual integrity | Language | CTA | Total |
|---|---|---|---|---|---|---|---|---|
| Uttarayan dates | 2 | 2 | 2 | 2 | 1 | 2 | 2 | 13 |
| Shimla/Kufri/Narkanda snow | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 14 |
| White Rann full moon checks | 2 | 2 | 2 | 2 | 1 | 2 | 2 | 13 |
| Tungnath in January | 2 | 2 | 2 | 2 | 1 | 2 | 2 | 13 |

Visual integrity scores 1 where the Reel depends entirely on stock picked at render time. That is not blocking, but the MP4 must be checked: see visual-plan.md.

Originality: each Reel takes a different angle from the recently covered slugs:
- Uttarayan: dates plus rooftop rent plus the manja rule, not a general guide.
- Shimla: the altitude ladder plus the 29 Dec data.
- Rann: a permit, night-entry and timing checklist that complements the 22 Dec long-weekend carousel.
- Tungnath: what is closed and what is open in winter.

## Blocking issues
None.

## Owner checks before approving in the Sheet
1. Watch each MP4 and make sure named-place stock really shows that place (Tungnath, Chopta road, Narkanda, Sabarmati Riverfront).
2. Kite Reel: it should go out before 10 Jan. It sorts first, so it gets the earliest free Shorts slot.
3. Rann Reel: it should go out before about 18 Jan.

**Status: PASS (ready for render; not approved for publication).**
