# pin-autoposter

Generates 2 Arabic posts a day (AI tools for college students), sends each to Telegram
for approval, then stops. Publishing is a placeholder in `publisher.py` for now.

Secrets needed (Settings > Secrets and variables > Actions):
`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `GEMINI_API_KEY`

Optional: put an Arabic `.ttf` font (e.g. Cairo or Tajawal Bold) in `fonts/` and it is used first.
Optional: add a `BRAND_HANDLE` env var in the workflow to print your account name on the image.
