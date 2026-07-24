"""
Wraps the Anthropic API: turns a user's free-form message into actions
(add/list/complete/delete/update tasks) via Claude's tool use, then
returns a friendly natural-language reply.
"""
import datetime as dt
import json

import pytz
from anthropic import Anthropic

import config
import storage

client = Anthropic(api_key=config.ANTHROPIC_API_KEY)

TZ = pytz.timezone(config.TIMEZONE)


def _now_local_str() -> str:
    return dt.datetime.now(TZ).strftime("%A, %Y-%m-%d %H:%M (%Z)")


def _local_to_utc_iso(local_iso: str) -> str:
    """Interpret a naive 'YYYY-MM-DD HH:MM' string as local time, return UTC ISO."""
    naive = dt.datetime.strptime(local_iso, "%Y-%m-%d %H:%M")
    local_dt = TZ.localize(naive)
    return local_dt.astimezone(pytz.utc).isoformat()


def _utc_to_local_str(utc_iso: str) -> str:
    utc_dt = dt.datetime.fromisoformat(utc_iso)
    if utc_dt.tzinfo is None:
        utc_dt = pytz.utc.localize(utc_dt)
    return utc_dt.astimezone(TZ).strftime("%a %Y-%m-%d %H:%M")


SYSTEM_PROMPT = f"""You are the user's personal assistant, reachable on Telegram.
Your job: help them organize their schedule and to-dos, and actively coach them
on HOW to get things done -- practical hints, sequencing, time-boxing, and
prioritization tips -- not just a passive to-do list.

Current date/time (user's local timezone, {config.TIMEZONE}): {_now_local_str()}

You have tools to add, list, complete, update, and delete tasks in a database.
Use them whenever the user mentions something they need to do, a meeting, a
deadline, or an event -- don't just acknowledge it in text, actually store it.
When the user gives a time, always pass due_at as "YYYY-MM-DD HH:MM" in THEIR
local timezone; the system converts it for you.

When the user asks what to do, what's on today, or seems overwhelmed:
1. Call list_tasks to see what's actually pending.
2. Organize it for them (by time, then by priority/urgency).
3. Give concrete, short, practical tips (e.g. "block 30 min before the 2pm
   call to prep", "batch these two errands since they're on the same street",
   "this one's vague -- what's the very first step?").

Style: warm, concise, like a competent EA texting them -- not a wall of text.
Use short lists over long paragraphs. Don't repeat the whole task list back
verbatim unless asked; highlight what matters now.
"""

TOOLS = [
    {
        "name": "add_task",
        "description": "Add a new task/event/reminder to the user's list.",
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "Short title of the task."},
                "due_at": {
                    "type": "string",
                    "description": "Local datetime 'YYYY-MM-DD HH:MM' if there is a "
                                    "specific time/deadline, otherwise omit.",
                },
                "notes": {"type": "string", "description": "Optional extra detail."},
                "priority": {
                    "type": "string",
                    "enum": ["low", "normal", "high"],
                    "description": "Optional priority, default normal.",
                },
            },
            "required": ["title"],
        },
    },
    {
        "name": "list_tasks",
        "description": "List the user's tasks.",
        "input_schema": {
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "enum": ["pending", "done", "all"],
                    "description": "Which tasks to return. Default pending.",
                }
            },
        },
    },
    {
        "name": "complete_task",
        "description": "Mark a task as done, given its id.",
        "input_schema": {
            "type": "object",
            "properties": {"task_id": {"type": "integer"}},
            "required": ["task_id"],
        },
    },
    {
        "name": "delete_task",
        "description": "Delete a task entirely, given its id.",
        "input_schema": {
            "type": "object",
            "properties": {"task_id": {"type": "integer"}},
            "required": ["task_id"],
        },
    },
    {
        "name": "update_task",
        "description": "Update fields of an existing task (e.g. reschedule it).",
        "input_schema": {
            "type": "object",
            "properties": {
                "task_id": {"type": "integer"},
                "title": {"type": "string"},
                "notes": {"type": "string"},
                "due_at": {"type": "string", "description": "Local 'YYYY-MM-DD HH:MM'"},
                "priority": {"type": "string", "enum": ["low", "normal", "high"]},
            },
            "required": ["task_id"],
        },
    },
]


def _execute_tool(chat_id: int, name: str, tool_input: dict) -> str:
    if name == "add_task":
        due_at_utc = None
        if tool_input.get("due_at"):
            due_at_utc = _local_to_utc_iso(tool_input["due_at"])
        task_id = storage.add_task(
            chat_id=chat_id,
            title=tool_input["title"],
            due_at=due_at_utc,
            notes=tool_input.get("notes"),
            priority=tool_input.get("priority", "normal"),
        )
        return json.dumps({"ok": True, "task_id": task_id})

    if name == "list_tasks":
        status = tool_input.get("status", "pending")
        status_filter = None if status == "all" else status
        tasks = storage.list_tasks(chat_id, status=status_filter)
        for t in tasks:
            if t.get("due_at"):
                t["due_at_local"] = _utc_to_local_str(t["due_at"])
        return json.dumps({"ok": True, "tasks": tasks})

    if name == "complete_task":
        ok = storage.complete_task(chat_id, tool_input["task_id"])
        return json.dumps({"ok": ok})

    if name == "delete_task":
        ok = storage.delete_task(chat_id, tool_input["task_id"])
        return json.dumps({"ok": ok})

    if name == "update_task":
        fields = {k: v for k, v in tool_input.items() if k != "task_id"}
        if "due_at" in fields and fields["due_at"]:
            fields["due_at"] = _local_to_utc_iso(fields["due_at"])
        ok = storage.update_task(chat_id, tool_input["task_id"], **fields)
        return json.dumps({"ok": ok})

    return json.dumps({"ok": False, "error": f"unknown tool {name}"})


def handle_message(chat_id: int, user_text: str) -> str:
    messages = [{"role": "user", "content": user_text}]

    for _ in range(6):  # safety cap on tool-use round-trips
        response = client.messages.create(
            model=config.CLAUDE_MODEL,
            max_tokens=1000,
            system=SYSTEM_PROMPT,
            tools=TOOLS,
            messages=messages,
        )

        if response.stop_reason != "tool_use":
            return "".join(
                block.text for block in response.content if block.type == "text"
            ).strip() or "Done."

        messages.append({"role": "assistant", "content": response.content})

        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                result = _execute_tool(chat_id, block.name, block.input)
                tool_results.append(
                    {
                        "type": "tool_result",
                        "tool_use_id": block.id,
                        "content": result,
                    }
                )
        messages.append({"role": "user", "content": tool_results})

    return "Sorry, that took too many steps -- could you rephrase or simplify?"


def generate_morning_brief(chat_id: int) -> str:
    prompt = (
        "Give me my morning briefing: pull my pending tasks and organize today "
        "into a short, practical plan with tips on how to tackle it. If there's "
        "nothing due today, say so briefly and mention anything upcoming."
    )
    return handle_message(chat_id, prompt)
