"""
Telegram Personal Assistant bot.

Run with:  python bot.py
See README.md for setup (BotFather token, Anthropic API key, VPS deployment).
"""
import datetime as dt
import logging

import pytz
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    filters,
)

import config
import storage
import claude_agent

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO
)
logger = logging.getLogger(__name__)

TZ = pytz.timezone(config.TIMEZONE)


# ---------- Command handlers ----------

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Hey! I'm your personal assistant. \n\n"
        "Just tell me what's on your plate -- tasks, meetings, deadlines, "
        "random errands -- in plain language, and I'll keep track of it, "
        "organize your day, and give you tips on how to tackle it.\n\n"
        "Try:\n"
        "  \u2022 \"I have a dentist appointment tomorrow at 3pm\"\n"
        "  \u2022 \"remind me to send the invoice by Friday\"\n"
        "  \u2022 \"what should I focus on today?\"\n\n"
        "Commands: /today  /tasks  /done <id>  /help"
    )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "/today - your organized plan for today, with tips\n"
        "/tasks - list everything pending\n"
        "/done <id> - mark a task complete\n"
        "/delete <id> - remove a task\n"
        "Or just talk to me normally about what you need to do."
    )


async def today_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id=chat_id, action="typing")
    reply = claude_agent.generate_morning_brief(chat_id)
    await update.message.reply_text(reply)


async def tasks_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    tasks = storage.list_tasks(chat_id, status="pending")
    if not tasks:
        await update.message.reply_text("Nothing pending -- you're all clear! ")
        return
    lines = []
    for t in tasks:
        when = ""
        if t["due_at"]:
            local_dt = dt.datetime.fromisoformat(t["due_at"]).replace(tzinfo=pytz.utc).astimezone(TZ)
            when = f" (due {local_dt.strftime('%a %d %b, %H:%M')})"
        prio = " \u2757" if t["priority"] == "high" else ""
        lines.append(f"#{t['id']} {t['title']}{when}{prio}")
    await update.message.reply_text("\n".join(lines))


async def done_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not context.args:
        await update.message.reply_text("Usage: /done <task_id>")
        return
    try:
        task_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Task id must be a number, e.g. /done 3")
        return
    ok = storage.complete_task(chat_id, task_id)
    await update.message.reply_text("Marked as done \u2705" if ok else "Couldn't find that task id.")


async def delete_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    if not context.args:
        await update.message.reply_text("Usage: /delete <task_id>")
        return
    try:
        task_id = int(context.args[0])
    except ValueError:
        await update.message.reply_text("Task id must be a number, e.g. /delete 3")
        return
    ok = storage.delete_task(chat_id, task_id)
    await update.message.reply_text("Deleted." if ok else "Couldn't find that task id.")


async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    await context.bot.send_chat_action(chat_id=chat_id, action="typing")
    reply = claude_agent.handle_message(chat_id, update.message.text)
    await update.message.reply_text(reply)


# ---------- Scheduled jobs ----------

async def check_reminders(context: ContextTypes.DEFAULT_TYPE):
    due = storage.get_due_soon(config.REMINDER_LEAD_MINUTES)
    for task in due:
        local_dt = dt.datetime.fromisoformat(task["due_at"]).replace(tzinfo=pytz.utc).astimezone(TZ)
        try:
            await context.bot.send_message(
                chat_id=task["chat_id"],
                text=f"\u23f0 Reminder: \"{task['title']}\" is due {local_dt.strftime('%H:%M')}.",
            )
        except Exception as e:
            logger.warning(f"Failed to send reminder for task {task['id']}: {e}")
        storage.mark_notified(task["id"])


async def send_morning_briefs(context: ContextTypes.DEFAULT_TYPE):
    for chat_id in storage.get_all_chat_ids():
        try:
            brief = claude_agent.generate_morning_brief(chat_id)
            await context.bot.send_message(chat_id=chat_id, text=f"\u2600\ufe0f Good morning!\n\n{brief}")
        except Exception as e:
            logger.warning(f"Failed to send morning brief to {chat_id}: {e}")


def main():
    storage.init_db()

    app = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("today", today_cmd))
    app.add_handler(CommandHandler("tasks", tasks_cmd))
    app.add_handler(CommandHandler("done", done_cmd))
    app.add_handler(CommandHandler("delete", delete_cmd))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))

    job_queue = app.job_queue
    job_queue.run_repeating(
        check_reminders, interval=config.REMINDER_CHECK_INTERVAL_SECONDS, first=10
    )

    hh, mm = map(int, config.MORNING_BRIEF_TIME.split(":"))
    job_queue.run_daily(
        send_morning_briefs,
        time=dt.time(hour=hh, minute=mm, tzinfo=TZ),
    )

    logger.info("Bot starting...")
    app.run_polling()


if __name__ == "__main__":
    main()
