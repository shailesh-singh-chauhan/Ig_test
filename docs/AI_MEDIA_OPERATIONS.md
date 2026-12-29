# Thumbnail and AI motion operations

This document defines how Chalain Ghoomne prepares video covers and plans advanced motion work. Rendering and media preparation never publish content.

## 1. Video covers

| Format | Output | Source image | Where it is used |
|---|---|---|---|
| YouTube Short | 1080x1920 portrait JPG | Real frame from the rendered Short + brand overlay | Manual custom thumbnail selection in YouTube Studio, where the channel/account has the feature |
| Instagram Reel | Same 1080x1920 portrait JPG | Same vertical frame and overlay | Manual **Edit cover** selection in Instagram |
| Long YouTube video | 1280x720 landscape JPG | Strong real frame from the opening 30 seconds + brand overlay | YouTube video thumbnail |

The current renderers write `<id>_thumb.jpg` beside each MP4. Both the story-based renderer (`content/videos`) and legacy ShortScript renderer (`content/shorts`) produce portrait covers for Shorts/Reels. The GitHub Actions media release uploads the cover beside the MP4. The Instagram review pack links the cover and tells the owner how to select it.

The story writer should set `Story.thumbnail_text` to a short, specific 2-5 word line. For legacy ShortScript videos, the portrait cover uses the first scene's on-screen headline/tag or the title. The cover is a prepared asset, not an in-app Instagram draft and not an automatic YouTube/Instagram thumbnail selection.

## 2. Who does what

1. **Visual Director** chooses the right source media and identifies shots that could benefit from movement. It must state whether a still needs only a simple pan/zoom or something more ambitious.
2. **Motion Designer** writes `motion-plan.md`: treatment, source media, model/capability, duration, aspect ratio, exact prompt, disclosure and fallback. It does not spend credits.
3. **Thumbnail Designer** writes/validates the cover copy and checks the generated JPG at phone size.
4. **Content Quality Reviewer** checks the final render, destination accuracy, cover, sound, subtitles and AI disclosure.
5. **Team Lead / ChatGPT orchestrator** can execute approved Higgsfield requests through the connected Higgsfield tools in the ChatGPT session, then hand the resulting file back into the project for final editing.

The Claude Code agent profiles are planning/delegation profiles. They do not inherit ChatGPT's connected Higgsfield MCP connection. A scheduled GitHub Actions job also cannot call this chat's MCP connection.

## 3. Higgsfield capability routing

| Desired effect | Higgsfield route | Inputs required | Notes |
|---|---|---|---|
| Give a still photo cinematic movement | `generate_video` with image-to-video model (default Happy Wan, or Cinema Studio 4.0 when its camera controls are useful) | Source image | Use a short restrained move; keep true landmark features stable |
| Add a new camera move to an existing video | Editing Room Camera Move / angle | Source video (0.5-30 sec per listed model) | Choose a listed camera preset or describe a camera position/move |
| Transfer a person's motion from a reference clip to a still | Genjutsu motion control (`hf_mult_motion_control`) | One or more subject images + exactly one driving video | Review anatomy, clothing and identity continuity; get subject consent |
| Make a person speak in sync with a supplied recording | Higgsfield Intone | Speaker image(s) + supplied voice recording, or one continuous source video + audio | 4-30 sec; Intone accepts recordings, not just written scripts |
| Put text behind a moving subject | Rotoscope/matte + tracking + composite in an editor | Original video + reliable subject mask/alpha matte + text layer | Not yet automated in this repo. Do not promise this from one generation prompt |

The connected Higgsfield catalog and controls may change. At execution time the orchestrator should check the live model/tool constraints and the actual media roles rather than hard-code model settings from this document.

## 4. Example natural-language job briefs

Use these as briefs to the Motion Designer / ChatGPT orchestrator. The actual tool request is assembled with the chosen model's current schema and uploaded media IDs.

### A. Animate a landscape photo into a restrained aerial-style move
> Animate this supplied landscape photo into a 5-second 9:16 travel-video shot. Create a smooth, slow drone-like camera push forward with subtle left-to-right parallax and natural movement in clouds/trees. Preserve the actual landforms, buildings and visible signs; do not invent extra structures, roads, people or text. No cuts, no titles, no logos. This is a simulated cinematic move, not authentic drone footage.

### B. Apply a camera move to existing footage
> Re-film this 6-second source clip with a slow rising crane/tilt and a gentle push-in. Preserve the people, clothing, architecture, road layout and scene continuity. Do not add objects or signage. Keep the original destination recognizable.

### C. Transfer a presenter's movement
> Use the supplied driving clip only as the movement reference for the consenting presenter in the supplied image. Preserve the presenter's face, clothing and body proportions. Transfer the natural hand gesture and head movement; keep the background simple and consistent. No added dialogue or props.

### D. Lip-sync the creator to their own approved audio
> Lip-sync this supplied source video of the creator to the supplied approved voice recording. Keep the same person, face, clothing, framing and setting. Replace only the spoken audio; do not invent gestures, statements, endorsements or other speakers.

## 5. Execution, credits and handoff

- The ChatGPT orchestrator uploads the selected user/repo media to Higgsfield using the supported upload flow, or uses an authorized existing media reference.
- Before any paid generation, use the live estimate/credit tools and show the expected spend. Submit only after the owner explicitly approves that spend. Do not assume that a subscription includes unlimited generations.
- Keep a stable job/idempotency reference and do not resubmit an uncertain job under a new ID.
- Inspect the resulting video. Reject warped landmarks, faces, hands, text, inconsistent motion, watermarks or unwanted audio.
- Bring the accepted clip back to the repo for normal editing, captions, sound mix, AI disclosure and human review.
- If the user wants repeatable unattended GitHub generation, implement a separate server-side Higgsfield API integration with repository secrets, an explicit spend cap and tests. The existing `pipeline/higgsfield.py` is only a REST fallback for concept illustrations and their image-to-video clips; it is not the ChatGPT MCP connection and does not implement Intone, Genjutsu or the full owner-media workflow.

## 6. Human publishing boundary

Covers and rendered MP4s are review assets only. The owner still chooses the cover in Instagram/YouTube and manually uploads/schedules/publishes. No workflow in this document enables publishing.
