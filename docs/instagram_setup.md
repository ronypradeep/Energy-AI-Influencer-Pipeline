# Instagram Setup

Requirements: Instagram Business account, linked Facebook Page, Meta developer app with Instagram Graph API.

Token lifetime is 60 days. The pipeline refreshes on the 1st of each month via `refresh_access_token`.

Risk: repeated failed Reels uploads can trigger account suspension. Mitigation: limit daily posts to 1-2, no more than 2 retries, skip on persistent failure.