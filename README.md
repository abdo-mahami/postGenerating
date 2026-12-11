# Instagram AI-tools autoposter

Posts 2 tools a day (11:00 and 18:00, Algeria time) to Instagram. You approve each post on Telegram first.

## How it works
1. `tools.csv` is the single source of truth: tool name, link, description (assumed 100% accurate).
2. `rotation.py` picks the next tool. One pass = every tool once (30 tools = 15 days). Pass 1 follows the sheet
   order; later passes use a shuffled order, a different angle, a different theme and a different layout.
   If the sheet's tool list is unchanged, passes keep repeating. A changed tool list restarts from pass 1.
   Adding tools only keeps the current progress. A reminder is sent once per month if the sheet was not updated.
3. `writer.py` (Gemini) rewrites the description as: tool name, intro, blocks with points, link, follow call, hashtags.
4. `generate_image.py` makes the 4:5 image: logo card, hook, teaser, "details in the caption".
5. Telegram: Approve / Rewrite (same tool, new wording and design) / Next tool (skip it for this pass).
6. Approved posts are published to Instagram and logged in `posts.csv`.
7. `slot.py` blocks posts at night: a run later than 180 minutes after its slot is skipped.

## Files you maintain
- `tools.csv`  columns: name, link, description  (comma or semicolon separated, UTF-8)
- `logos/`     `<tool name with _ for spaces>.png`, 1000x1000

## Secrets (Settings > Secrets and variables > Actions)
TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID, GEMINI_API_KEY, IG_ACCESS_TOKEN

## Workflow buttons (Actions > Daily post > Run workflow)
- mode `check-sheet`: lists missing logos / bad links / short descriptions (sends the report to Telegram)
- mode `post` with "Dry run" ticked: full test, nothing is published, no tool is used up, nothing is saved

## Scheduler
Exact triggers come from a Cloudflare Worker (`scheduler/worker.js`, deployed in the Cloudflare dashboard).
GitHub's own cron (11:17 / 18:17) is only a backup.
