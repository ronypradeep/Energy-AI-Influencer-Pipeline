# Architecture

## Diagram

See `architecturee.png`.

## Stage table

| Stage | Input | Output | Failure behavior |
|---|---|---|---|
| Ingestion | RSS feeds | Article list | Skip failed feed, log |
| Fact-check | Article | verdict + facts | Skip if confidence < 0.7 |
| Script | Facts | JSON script | Abort run on failure |
| Localization | English script | Translated scripts | Discard language on QA fail |
| Render | Script text | Video URL | Skip language on failure |
| Publish | Video URL | Media ID | Retry once, then skip |