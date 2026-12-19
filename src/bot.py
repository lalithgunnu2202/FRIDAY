from dotenv import load_dotenv
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
import os

from sales_agent import agent

load_dotenv()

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
    await update.message.reply_text(welcome_text)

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
    await update.message.reply_text(help_text, parse_mode='Markdown')



async def send_reply(update: Update, reply: list):
    """Send one reply: [text] or [text, image_url]."""
    if len(reply) == 2:
        await update.message.reply_photo(photo=reply[1], caption=reply[0])
    elif len(reply) == 1:
        await update.message.reply_text(reply[0])

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE, text=None):
    user_text = text or update.message.text
    user_ph_no = update.effective_user.id
    # Show "typing" indicator
    await update.message.chat.send_action(action="typing")
    try:
        print(user_ph_no)
        response = agent(user_text,str(user_ph_no))
        print(response)

        # A list of replies (one per product) is sent as separate messages
        if len(response) > 0 and isinstance(response[0], list):
            replies = response
        else:
            replies = [response]

        for reply in replies:
            await send_reply(update, reply)

    except Exception as e:
        error_msg = f"❌ Error: {str(e)[:100]}..."
        # More specific error messages
        print(str(e))
        if "rate limit" in str(e).lower() or "429" in str(e):
            error_msg = "⚠️ Rate limit exceeded. Free models allow ~2 requests per minute. Please wait a moment."
        elif "404" in str(e):
            error_msg = "❌ Model not found. The AI model might be unavailable. Try changing the model in code."
        
        await update.message.reply_text(error_msg)

async def error_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Log errors."""

def main():
    """Start the bot."""
    # Get bot token from environment
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    
    if not token:
        print("❌ Please set TELEGRAM_BOT_TOKEN in your .env file")
        print("Get a token from @BotFather on Telegram")
        return
    
    # Create Application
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
    
    # Add command handlers
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))
    
    # Add message handler for regular messages
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    # Add error handler
    application.add_error_handler(error_handler)
    
    # Start the bot
    print("🤖 Bot is starting...")
    print(f"✅ Using token: {token[:10]}...")
    print("Press Ctrl+C to stop")
    
    # Run the bot until Ctrl+C
    application.run_polling(stop_signals=False,allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()