from telethon.sync import TelegramClient
from telethon.sessions import StringSession

api_id = int(input("Введите API_ID (с my.telegram.org): ").strip())
api_hash = input("Введите API_HASH (с my.telegram.org): ").strip()

with TelegramClient(StringSession(), api_id, api_hash) as client:
    print("\nВаш TG_SESSION (сохраните его в GitHub Secrets):\n")
    print(client.session.save())
