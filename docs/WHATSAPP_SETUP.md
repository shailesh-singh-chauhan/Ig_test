# WhatsApp review-ready notifications

The render workflow can send one WhatsApp message when fresh Reels/Shorts or carousels have completed rendering, have been added to the approval queue, and their review links have been pushed to GitHub.

This is a notification only. It does not upload media to Instagram, create an in-app Instagram Draft, schedule content, approve queue rows or publish anything.

## 1. Set up WhatsApp Business Cloud API

Use Meta's [WhatsApp Business Platform](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview) and its Cloud API. You need a WhatsApp Business Platform phone number, a Meta app with WhatsApp configured, a phone-number ID and an access token with `whatsapp_business_messaging` permission.

Use a recipient phone number that has explicitly opted in to receive your business's WhatsApp notifications. Keep the recipient number and access token private; do not put them in the repository or chat.

## 2. Create and approve a Utility template

In WhatsApp Manager / Meta Business Suite, create a message template:

- Name: `chalain_review_ready`
- Category: `UTILITY`
- Language: `English (US) / en_US`
- Component: one BODY, with exactly four positional text placeholders.

Suggested body text:

```text
Chalain Ghoomne update: {{1}} is ready for your review.

{{2}}

Suggested time(s): {{3}}

Open the approval queue: {{4}}

This is a draft for review only. Nothing has been published.
```

Provide sample values during template submission:
- {{1}}: `2 Reels/Shorts and 1 carousel ready for review`
- {{2}}: `Reel: Winter in Gulmarg — https://github.com/example/review`
- {{3}}: `30 Dec at 18:30 (Low confidence)`
- {{4}}: `https://docs.google.com/spreadsheets/d/your-sheet-id`

Submit the template and wait until Meta marks it approved. The code sends this approved template; it does not create or approve templates on your behalf. Meta can reclassify or reject a template.

## 3. Add GitHub Actions configuration

In GitHub → **Ig_test** → Settings → Secrets and variables → Actions, add these repository secrets:

| Secret | Value |
|---|---|
| `WHATSAPP_PHONE_NUMBER_ID` | The WhatsApp Business phone-number ID shown in Meta |
| `WHATSAPP_ACCESS_TOKEN` | A suitable token with `whatsapp_business_messaging` permission |
| `WHATSAPP_RECIPIENT` | Your opted-in WhatsApp number in international format, e.g. digits with country code |

Add these repository variables:

| Variable | Value |
|---|---|
| `WHATSAPP_NOTIFICATIONS_ENABLED` | `true` |
| `WHATSAPP_RECIPIENT_OPTED_IN` | `true` only after you've explicitly opted in this number to receive these alerts |
| `WHATSAPP_TEMPLATE_NAME` | `chalain_review_ready` |
| `WHATSAPP_TEMPLATE_LANGUAGE` | `en_US` |
| `WHATSAPP_GRAPH_API_VERSION` | `v27.0` (or another currently supported version) |

Leave `WHATSAPP_NOTIFICATIONS_ENABLED` unset or `false` until the number, token, opt-in and approved template are all ready.

## 4. What the notification contains

After a successful render and GitHub push, the workflow sends one aggregated WhatsApp message for that run. It includes:
- count of new Reels/Shorts and carousels;
- each item's title and review link (up to eight in the message);
- planned date and recommended IST posting time with confidence;
- link to the central approval Sheet, which lists all items.

The recommendation comes from the existing best-time schedule. With a small sample, it will explicitly say low confidence.

If WhatsApp is not configured or Meta rejects the message, the workflow logs the error and falls back to the existing Telegram / GitHub Actions summary where configured. A notification failure does not fail rendering.

## 5. Safety and cost

- Messages use an approved Utility template, not arbitrary free-form outbound text.
- Do not message recipients who have not opted in. Respect stop/opt-out requests.
- The Cloud API can incur Meta messaging charges depending on current pricing and message category. Check the current Meta rate card before enabling.
- Secrets and recipient numbers never enter source files, manifests or committed logs.
- The notification has no publish controls. All posting remains manual-only.

Official references:
- [WhatsApp Business Platform overview and Cloud API example](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview)
- [WhatsApp template message documentation](https://developers.facebook.com/docs/graph-api/reference/whats-app-business-account/message_templates/)
- [Template creation and management](https://developers.facebook.com/docs/graph-api/reference/whats-app-business-account/message_templates)
- [Meta's opt-in documentation](https://developers.facebook.com/documentation/business-messaging/whatsapp/getting-opt-in)
