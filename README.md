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
