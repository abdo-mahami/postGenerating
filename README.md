# pin-autoposter

Generates 2 Arabic posts a day (AI tools for college students), sends each to Telegram
for approval, then stops. Publishing is a placeholder in `publisher.py` for now.

Secrets needed (Settings > Secrets and variables > Actions):
`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `GEMINI_API_KEY`

Optional: put an Arabic `.ttf` font (e.g. Cairo or Tajawal Bold) in `fonts/` and it is used first.
Optional: add a `BRAND_HANDLE` env var in the workflow to print your account name on the image.

## v2 features
- Decline = a new post (different tool) is generated right away, up to `MAX_ATTEMPTS`.
- Approve = lossless PNG file + copy buttons (title / text / hashtags) + Pinterest / Instagram links.
- Approved titles are logged in `posts.csv`.

## v3: grounded, verified posts
- Tools come from a curated list (`TOOLS` in `generate_text.py`) with official links.
- The official site is downloaded and the AI may only use that text.
- Every tip needs a verbatim quote from the site; unsupported tips are dropped.
- Run the workflow with mode `check-tools` to test every link (no Telegram, no post).

## v4: Instagram publishing
- Secret `IG_ACCESS_TOKEN` turns Instagram on (leave it out = off). `IG_ACCOUNT_ID` is optional (auto-detected).
- Approve in Telegram -> 4:5 image is put on the `media` branch (repo must be PUBLIC) -> Instagram publishes it.
- Manual runs default to a DRY RUN (everything is checked, nothing is published). Scheduled runs publish.
- `IG_AI_LABEL: "true"` marks posts as AI-generated on Instagram.

## v5: sturdier text step
- Quote check tolerates one miscopied word; model asked for 5 candidate tips (3 must verify) and short quotes.
- Up to 8 tools / 10 Gemini calls per post; failure messages list why each tool was skipped.

## v6: reliable schedule
GitHub's own cron is only a BACKUP (11:17 / 18:17, off the top of the hour). The exact triggers come from
cron-job.org calling the GitHub API. `slot.py` makes sure each slot (11:00 / 18:00 Algeria time) is handled
once and that a run more than 180 minutes late is skipped (you get a Telegram note).

cron-job.org job (create one per slot):
- URL:    https://api.github.com/repos/OWNER/REPO/actions/workflows/post.yml/dispatches
- Method: POST
- Headers: Accept: application/vnd.github+json | Authorization: Bearer YOUR_TOKEN |
           X-GitHub-Api-Version: 2022-11-28 | Content-Type: application/json
- Body:   {"ref":"main","inputs":{"trigger":"external","ig_dry_run":"false"}}
- Success = HTTP 204
Token: GitHub > Settings > Developer settings > Fine-grained tokens, only this repo, permission "Actions: Read and write".
