# AI media fallback

The render pipeline now uses this order:

1. Owner media library (where a matching, approved asset exists).
2. Licensed stock sources already configured in `pipeline/stock.py` / Pexels b-roll.
3. Existing Gemini image generation for illustration prompts.
4. Optional Higgsfield API fallback:
   - Muse Image 2.0 for a missing illustrative still.
   - Kling 4.5 Preview image-to-video for missing vertical b-roll.
5. Existing branded still/card fallback if all providers fail.

AI visuals are deliberately editorial illustrations, not fabricated documentary photos of named landmarks. Carousel slides and Reels receive AI-visual badges/disclosure when an AI fallback is used.

## Enable Higgsfield in GitHub Actions

Higgsfield's API has separate pay-as-you-go USD billing. It does **not** use credits from a Higgsfield website subscription or the ChatGPT Higgsfield connector.

1. Create API credentials in [Higgsfield Console](https://open.higgsfield.ai/api-keys).
2. In GitHub repository Settings → Secrets and variables → Actions → Secrets, add:
   - `HF_API_KEY_ID`
   - `HF_API_KEY_SECRET`
3. Under Actions → Variables, set `HIGGSFIELD_ENABLED` to `true`.
4. Keep the spend limits in `.github/workflows/content-render.yml` conservative and adjust only after checking actual usage.

The integration estimates every request before submitting it, uses idempotency keys, downloads completed media into the repository/cache, and fails closed if the estimate is missing or exceeds the configured limits.

Current render workflow limits:
- Maximum per asset: USD 1.25
- Maximum per workflow run: USD 3.00
- Maximum accepted generation requests per run: 4

The feature is disabled unless the Actions variable is explicitly set to `true` and both secrets are present. With no credentials or when a budget cap is reached, the renderer continues to its existing fallback rather than failing the whole post.

## Local development

Copy the four Higgsfield settings from `.env.example` into your local `.env` only after creating API credentials. Keep `HIGGSFIELD_ENABLED=false` until you intentionally want paid generation. Never put credentials in YAML, source files, prompts, or commits.

## Scope note

The Higgsfield ChatGPT connector and the Text-to-Image / Video Prompt Generator chat tools can help create assets and prompts inside ChatGPT. GitHub Actions cannot invoke those chat-only tools directly. For unattended automation, this repository uses the official Higgsfield server API and the existing Gemini API integration instead.
