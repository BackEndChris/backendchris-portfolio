# 0008: Uploaded images

**Status:** proposed with milestone L3; accepted when its pull request is merged

## Context
The owner uploads a profile photo and a link preview image in the admin panel. Uploads are untrusted input, the container has 256 MB and a read-only filesystem, and pictures must survive releases and be restorable.

## Decision
- Accept JPEG, PNG and WebP, recognised by content. At most 8 MB and 20 million pixels, checked before decoding; no animations; one picture processed at a time.
- Store only a new JPEG made from the pixels: turned upright, converted to sRGB, transparency on white, centre-cropped (photo 800×800, preview 1200×630). No metadata survives.
- File name from the content hash, on the external volume `portfolio_media` mounted at `/srv/app/media`. The address is kept in the existing content slots (`photo`, `seo_image`); no media table.
- Replacing or removing deletes the old file after the database points elsewhere. A stored address without a file is treated as not set, and the release check reports it.
- Served by the app at `/media/<name>`, only names of that form.

## Why
Re-encoding removes what validation cannot judge. One volume and two slots are enough for two pictures.

## Alternatives considered
The PRD's `media_file` table (nothing needs a library of files); keeping the originals (keeps metadata and needs more backup); storing images in the database (simpler backup, larger dumps and every request reads it).

## Consequences
The database dump no longer holds everything: backups and restores must include the volume. Restoring an older database can refer to a picture that was deleted since; the site then hides it and the owner uploads it again.
