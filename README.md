# Telegram Personal Assistant (powered by Claude)

A Telegram bot you talk to like a personal assistant. Tell it what's on your
plate — tasks, meetings, deadlines, errands — in plain language. It:

- Understands and stores your schedule/tasks (using Claude's tool use)
- Organizes your day and tells you what to focus on (`/today`)
- Sends timely reminders before things are due
- Sends a daily morning briefing with practical tips on how to tackle the day
- Lets you list, complete, or delete tasks (`/tasks`, `/done`, `/delete`)

---

## 1. Get a Telegram bot token

1. Open Telegram, search for **@BotFather**, start a chat.
2. Send `/newbot`, follow the prompts (choose a name and a username ending in `bot`).
3. BotFather gives you a token like `123456789:AAExampleTokenReplaceMe`. Save it.

## 2. Get an Anthropic API key

1. Go to https://console.anthropic.com/, sign in, and create an API key.
2. Add billing — the API is pay-as-you-go (separate from a claude.ai subscription).

## 3. Push this project to a GitHub repo

```bash
cd telegram_assistant
git init
git add .
git commit -m "Personal assistant bot"
```

Create a new repo on GitHub, then:

```bash
git remote add origin https://github.com/YOUR_USERNAME/telegram-assistant.git
git branch -M main
git push -u origin main
```

`.gitignore` is already set up so your `.env` (secrets) and local `assistant.db`
never get pushed.

## 4. Deploy on Railway

1. Go to https://railway.app, **New Project → Deploy from GitHub repo**, pick
   the repo you just pushed.
2. Railway will detect the `Procfile` and `requirements.txt` and build it
   automatically (using Nixpacks) — no Dockerfile needed.
3. In the Railway project, go to **Variables** and add:
   - `TELEGRAM_BOT_TOKEN`
   - `ANTHROPIC_API_KEY`
   - `TIMEZONE` (e.g. `Asia/Kuala_Lumpur`, `America/New_York`, `Europe/London`)
   - `DB_PATH` = `/data/assistant.db` (see step 5 — don't skip this)
   - Optionally: `CLAUDE_MODEL`, `MORNING_BRIEF_TIME`, `REMINDER_LEAD_MINUTES`
4. Under **Settings → Deploy**, make sure the start command is `python bot.py`
   (Railway usually picks this up from the Procfile automatically).
5. Since this bot has no web endpoint (it just polls Telegram), Railway may
   flag it as unhealthy if it expects an HTTP port — that's fine, just make
   sure the service type isn't set to require a health check. There's nothing
   else to configure; it doesn't need a public URL.

## 5. Add a Volume for persistent storage (important)

Railway's filesystem resets on every redeploy unless you attach a **Volume** —
without this, your tasks would vanish every time you push an update.

1. In your Railway service, go to **Volumes → New Volume**.
2. Mount it at `/data`.
3. Make sure the `DB_PATH` variable (step 4 above) is set to `/data/assistant.db`
   so the database lives on the volume instead of the ephemeral container disk.

## 6. Deploy and test

Push a commit (or just click **Deploy** in Railway) and check the **Deploy Logs**
tab — you should see `Bot starting...` with no errors. Then open Telegram, find
your bot by its username, and send `/start`. Try:
- "I have a dentist appointment tomorrow at 3pm"
- "remind me to send the invoice by Friday 5pm"
- "what should I focus on today?"

From now on, any `git push` to your repo triggers an automatic redeploy —
your tasks stay safe on the Volume across deploys.

---

## How to use it day-to-day

| What you do | What happens |
|---|---|
| Just message it normally about a task/event | Claude extracts the details and stores it |
| `/today` | Organized plan for today with tips on how to tackle it |
| `/tasks` | Raw list of everything pending, with ids |
| `/done 3` | Marks task #3 complete |
| `/delete 3` | Removes task #3 |
| (automatic) | Reminder ~15 min before something is due |
| (automatic) | Morning briefing every day at the time set in `.env` |

You can also just talk to it naturally — "move my dentist thing to Friday",
"what's overdue?", "I'm overwhelmed, what should I do first?" — since Claude
interprets the message and decides which actions to take.

## Customization

All of these are set in `.env`:
- `MORNING_BRIEF_TIME` — when the daily briefing is sent (24h `HH:MM`, your local time)
- `REMINDER_LEAD_MINUTES` — how far ahead of a deadline to remind you
- `CLAUDE_MODEL` — swap models if you want (e.g. a faster/cheaper one)
- `TIMEZONE` — must be a valid IANA name (list: https://en.wikipedia.org/wiki/List_of_tz_database_time_zones)

## Notes on privacy/data

- Everything is stored locally in a SQLite file (`assistant.db`) on your own
  VPS — nothing is stored by Anthropic beyond standard API request handling.
- The bot works for multiple people if you share it, since tasks are scoped
  per Telegram chat — but it's designed as a single-user personal assistant.

## Troubleshooting

- **Bot doesn't respond**: check the **Deploy Logs** tab in Railway for
  errors — usually a bad token, missing API key/billing, or a missing
  environment variable.
- **"Conflict: terminated by other getUpdates request"**: you have two
  instances of the bot running at once (e.g. testing locally while Railway
  is also running it) — stop one of them.
- **Tasks disappeared after a redeploy**: you're missing the Volume setup
  from step 5, or `DB_PATH` isn't pointed at it.
- **Wrong reminder times**: double check `TIMEZONE` in Railway's Variables
  matches where you actually are.
- **Testing locally before deploying**: you can still run `python bot.py`
  on your own machine with a local `.env` file (see `.env.example`) — just
  make sure only one copy (local or Railway) is running at a time.
