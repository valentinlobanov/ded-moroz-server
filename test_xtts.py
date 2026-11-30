import os

from dotenv import load_dotenv
import requests

load_dotenv()
API_KEY = os.environ.get("FISH_API_KEY")
assert API_KEY, "FISH_API_KEY не найден в .env"

response = requests.post(
    "https://api.fish.audio/v1/tts",
    headers={
        "Authorization": f"Bearer {API_KEY}",
        "model": "s2.1-pro-free",  # вот здесь — заголовок, а не поле json
        "Content-Type": "application/json",
    },
    json={
        "text": "[laughing]Хо-хо-хо![/laughing] Здравствуй, Давид! Это Дед Мороз. Я звоню тебе с Северного полюса!",
        "reference_id": "fae6fa8fee9343049eecc1a1ffcb2acb",
        "format": "mp3",
    },
    timeout=120,
)
if not response.ok:
    print("статус:", response.status_code)
    print("ответ сервера:", response.text[:500])
    response.raise_for_status()

with open("test_fish.mp3", "wb") as f:
    f.write(response.content)
print("готово: test_fish.mp3")
