import urllib.error
import urllib.parse
import urllib.request


def send_telegram_message(token: str, chat_id: str, text: str) -> bool:
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body = urllib.parse.urlencode({"chat_id": chat_id, "text": text}).encode()

    try:
        with urllib.request.urlopen(url, data=body, timeout=10) as reply:
            return reply.status == 200
    except (urllib.error.URLError, TimeoutError) as e:
        # Log only the error type: the URL in the message contains the bot token
        print(f"ERROR: Telegram notification failed: {type(e).__name__}")
        return False
