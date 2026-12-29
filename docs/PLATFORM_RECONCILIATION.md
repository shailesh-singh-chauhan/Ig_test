# Reconcile the approval Sheet to live social uploads

The one-off **Reconcile live Instagram + YouTube to approval Sheet** workflow reverse-checks the channel accounts, then makes the Queue tab an inventory of content that is actually present on either platform.

## What it checks

- Instagram feed posts and Reels using the Instagram Graph API.
- The authenticated YouTube channel's uploads playlist, including private and unlisted uploads visible to the authenticated channel owner.

It ignores Instagram Stories because they are ephemeral. For YouTube, private and unlisted videos remain in the Queue inventory and are labelled in **Your notes** with their visibility.

## What it changes

1. Fetches both complete inventories. If either API is inaccessible, pagination is incomplete, or credentials are missing, the workflow stops without clearing anything.
2. Copies the current Queue tab into a dated `Archive YYYYMMDD-HHMMSS` tab inside the same Google spreadsheet.
3. Matches uploads to the three repository queue CSVs by exact platform ID first, then by a near-exact title/caption hook. Ambiguous titles are not guessed.
4. Adds platform uploads that have no matching repository queue record as external published items.
5. Removes draft, pending, approved, rejected, and otherwise unmatched rows from the active Queue tab and source CSV queues.
6. Commits the reconciled CSV queues and `content/reconciliation/latest.json` back to GitHub.

This is a destructive cleanup of the active Queue and source CSV queues. The original sheet contents are kept in the dated archive tab before the active tab is changed. Content files and rendered media in the repository are not deleted.

## Run it

The workflow uses these existing GitHub Actions secrets:

- `IG_USER_ID`, `IG_ACCESS_TOKEN`
- `YT_CLIENT_ID`, `YT_CLIENT_SECRET`, `YT_REFRESH_TOKEN`
- `DRIVE_REFRESH_TOKEN` or `DRIVE_REFRESH_TOKEN_1` (and optional `DRIVE_REFRESH_TOKEN_2`) for Google Sheets access
- `SHEET_ID` (optional when the ID remains in `config/brand.yaml`)

It uses Graph API `v27.0` by default; set the repository variable `GRAPH_API_VERSION` to override it.

Run **Actions → Reconcile live Instagram + YouTube to approval Sheet → Run workflow**. The report is committed at `content/reconciliation/latest.json`.

The regular three-hour `sheet-sync` will continue to mirror the reduced source queues, so removed drafts will not reappear. New weekly content will be added to the Queue again as usual.

No post is uploaded or published by this workflow.
