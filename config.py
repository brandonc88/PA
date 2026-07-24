"""
Configuration loaded from environment variables (see .env.example).
"""
import os
from dotenv import load_dotenv

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-5")

# IANA timezone name, e.g. "Asia/Kuala_Lumpur", "America/New_York"
TIMEZONE = os.getenv("TIMEZONE", "Asia/Kuala_Lumpur")

# Time (24h HH:MM) the daily morning briefing is sent, in the TIMEZONE above
MORNING_BRIEF_TIME = os.getenv("MORNING_BRIEF_TIME", "07:30")

# How many minutes before a due task the bot should send a reminder
REMINDER_LEAD_MINUTES = int(os.getenv("REMINDER_LEAD_MINUTES", "15"))

# How often (seconds) the bot checks for due/upcoming tasks
REMINDER_CHECK_INTERVAL_SECONDS = int(os.getenv("REMINDER_CHECK_INTERVAL_SECONDS", "60"))

DB_PATH = os.getenv("DB_PATH", "assistant.db")

if not TELEGRAM_BOT_TOKEN:
    raise RuntimeError("TELEGRAM_BOT_TOKEN is not set. Copy .env.example to .env and fill it in.")
if not ANTHROPIC_API_KEY:
    raise RuntimeError("ANTHROPIC_API_KEY is not set. Copy .env.example to .env and fill it in.")
