# Planned content archive

This folder contains generated but unpublished content that was removed from the active pipeline during the queue reset.

## Reset performed

- Archived 18 unqueued carousel draft folders from content/posts/.
- Archived 22 unqueued video/story folders from content/videos/.
- Kept the four carousel folders already verified as published on Instagram in content/posts/.
- Kept the Chandrashila Short folder already verified as published on YouTube in content/videos/.
- Kept content/plans/*.json as planning history. The planner reads those files to avoid repeating previously selected topics.
- The source CSV queues were already clean of pending/approved items; they retain only the six verified published platform records (four carousels and two Short/Reel entries). The long-video queue remains empty.

## Structure

- posts/: archived carousel folders; no longer scanned by the active carousel enqueue/render pipeline.
- videos/: archived story folders; no longer scanned by the active story render pipeline.

All content is preserved by moving the Git tree directories; image/video blobs are not duplicated. No live Instagram or YouTube posts were deleted and nothing was unpublished.
