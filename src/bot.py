from dotenv import load_dotenv
from cryptography.fernet import InvalidToken
from telegram import Update
from telegram.error import TelegramError
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import asyncio
from langsmith import uuid7

from sales_agent import agent
from dependencies import make_user_id, read_takeover, save_message
from merchants import can_serve, list_merchants, read_secret

load_dotenv()

RELOAD_SECONDS = 60

async def save_customer_message(update: Update, user_id: str, text: str):
    name = update.effective_user.full_name
    # In a thread, so a slow database does not freeze every merchant's bot
    await asyncio.to_thread(save_message, user_id, "customer", text, None, name)

async def reply_and_save(
    update: Update,
    user_id: str,
    text: str,
    parse_mode: str | None = None,
    usage: dict | None = None,
    trace_id: str | None = None,
):
    await update.message.reply_text(text, parse_mode=parse_mode)
    await asyncio.to_thread(save_message, user_id, "bot", text, usage=usage, trace_id=trace_id)

async def can_bot_reply(user_id: str, takeover_before: dict | None) -> bool:
    """False if a representative has the chat now, or had it since takeover_before was read."""
    takeover = await asyncio.to_thread(read_takeover, user_id)
    # When it cannot be checked, staying quiet is safer than talking over a representative
    if takeover is None or takeover_before is None:
        return False
    return not takeover["is_active"] and takeover["count"] == takeover_before["count"]

def find_user_id(update: Update, context: ContextTypes.DEFAULT_TYPE) -> str:
    merchant_id = context.application.bot_data["merchant_id"]
    return make_user_id(merchant_id, update.effective_user.id)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send a welcome message when /start is issued."""
    user = update.effective_user
    welcome_text = f"""
👋 Hello {user.first_name}!

I'm an AI assistant powered by SPES AI.

Available commands:
/start - To Start me
/help - Get help
/ask <question> - Ask me anything!

Just send me a message and I'll respond!
    """
    user_id = find_user_id(update, context)
    await save_customer_message(update, user_id, update.message.text)
    takeover = await asyncio.to_thread(read_takeover, user_id)
    if takeover is None or takeover["is_active"]:
        return
    await reply_and_save(update, user_id, welcome_text)

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Send help message."""
    help_text = """
🤖 **How to use this bot:**

1. Just type your question and send it!
2. Use commands:
   /ask <question> - Ask a question
   /help - This message
   Else Type any message i can handle it
    """
    user_id = find_user_id(update, context)
    await save_customer_message(update, user_id, update.message.text)
    takeover = await asyncio.to_thread(read_takeover, user_id)
    if takeover is None or takeover["is_active"]:
        return
    await reply_and_save(update, user_id, help_text, parse_mode='Markdown')



async def send_reply(
    update: Update, user_id: str, reply: list, usage: dict | None = None, trace_id: str | None = None
):
    """Send one reply: [text] or [text, image_url]."""
    if len(reply) == 2:
        await update.message.reply_photo(photo=reply[1], caption=reply[0])
        await asyncio.to_thread(
            save_message, user_id, "bot", reply[0], reply[1], usage=usage, trace_id=trace_id
        )
    elif len(reply) == 1:
        await reply_and_save(update, user_id, reply[0], usage=usage, trace_id=trace_id)

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE, text=None):
    user_text = text or update.message.text
    merchant_id = context.application.bot_data["merchant_id"]

    user_id = find_user_id(update, context)
    # Saved before the reply is worked out, so the admin sees it straight away
    await save_customer_message(update, user_id, user_text)

    takeover = await asyncio.to_thread(read_takeover, user_id)
    if takeover is None or takeover["is_active"]:
        return

    # Checked on every message, so a merchant with no credits stops at once
    if not can_serve(merchant_id):
        await reply_and_save(update, user_id, "Sorry, this service is temporarily unavailable.")
        return

    # Show "typing" indicator
    await update.message.chat.send_action(action="typing")
    usage = {}
    # Chosen here so it can be saved with the reply and looked up by the Chats page
    run_id = uuid7()
    trace_id = str(run_id)
    try:
        print(user_id)
        # Runs in a thread, so one slow LLM call does not freeze every merchant's bot
        response = await asyncio.to_thread(
            agent, user_text, user_id, usage, langsmith_extra={"run_id": run_id}
        )
        print(response)

        # A list of replies (one per product) is sent as separate messages
        if len(response) > 0 and isinstance(response[0], list):
            replies = response
        else:
            replies = [response]

        for reply in replies:
            # A representative may have joined while the reply was being generated
            if not await can_bot_reply(user_id, takeover):
                return
            await send_reply(update, user_id, reply, usage, trace_id)
            # Saved on the first reply only, so the tokens are not counted twice
            usage = None
            trace_id = None

    except Exception as e:
        # Details stay in the server log; the customer only sees a generic message
        print(f"Error while handling message: {e}")
        if not await can_bot_reply(user_id, takeover):
            return
        error_msg = "Something went wrong. Please try again with a different request."
        await reply_and_save(update, user_id, error_msg, usage=usage, trace_id=trace_id)

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Log errors."""

def build_application(token: str, merchant_id: str) -> Application:
    # Photo sends by URL can take longer than the 5s default while Telegram fetches the image
    application = (
        Application.builder()
        .token(token)
        .read_timeout(30)
        .write_timeout(30)
        .connect_timeout(30)
        .pool_timeout(30)
        .build()
    )
    # Handlers read this to know which merchant the chat belongs to
    application.bot_data["merchant_id"] = merchant_id

    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    application.add_error_handler(error_handler)
    return application

async def start_bot(merchant: dict) -> Application:
    token = read_secret(merchant, "bot_token")
    application = build_application(token, merchant["merchant_id"])
    await application.initialize()
    await application.start()
    await application.updater.start_polling(allowed_updates=Update.ALL_TYPES)
    print(f"🤖 Started bot for {merchant['merchant_id']}")
    return application

async def stop_bot(application: Application) -> None:
    await application.updater.stop()
    await application.stop()
    await application.shutdown()

async def sync_bots(running: dict) -> None:
    """Start bots for new merchants, restart changed tokens, stop removed merchants."""
    # A merchant who has only signed up has no bot token yet
    merchants = [merchant for merchant in list_merchants() if merchant.get("bot_token")]
    current_ids = [merchant["merchant_id"] for merchant in merchants]

    for merchant in merchants:
        merchant_id = merchant["merchant_id"]
        saved_token = merchant["bot_token"]
        entry = running.get(merchant_id)

        if entry is not None and entry["saved_token"] == saved_token:
            continue

        if entry is not None:
            await stop_bot(entry["application"])
            del running[merchant_id]

        try:
            application = await start_bot(merchant)
        except (TelegramError, InvalidToken) as e:
            # One merchant with a bad token must not stop the others.
            # Only the error type is logged, the message can contain the token
            print(f"ERROR: Could not start bot for {merchant_id}: {type(e).__name__}")
            continue
        running[merchant_id] = {"application": application, "saved_token": saved_token}

    for merchant_id in list(running):
        if merchant_id not in current_ids:
            await stop_bot(running[merchant_id]["application"])
            del running[merchant_id]
            print(f"Stopped bot for removed merchant {merchant_id}")

async def run_all_bots() -> None:
    running = {}
    print("Press Ctrl+C to stop")
    try:
        while True:
            await sync_bots(running)
            await asyncio.sleep(RELOAD_SECONDS)
    finally:
        for entry in running.values():
            await stop_bot(entry["application"])

def main():
    """Start one bot per merchant."""
    try:
        asyncio.run(run_all_bots())
    except KeyboardInterrupt:
        print("Bots stopped")

if __name__ == '__main__':
    main()