# gen_audio_xtts.py — генерация аудио XTTS-v2 (клонирование голоса) + манифест
# запускать в venv_xtts (Python 3.11)
import os

os.environ["COQUI_TOS_AGREED"] = "1"  # лицензия XTTS: соглашаемся программно

import json
import pathlib
import re
import wave

import numpy as np
from TTS.api.tts import TTS

VERSION = 1
OUT = pathlib.Path("public/audio")

NAMES = {"Давид": "david"}
COLORS = {
    "red": "красный",
    "orange": "оранжевый",
    "yellow": "жёлтый",
    "green": "зелёный",
    "light_blue": "голубой",
    "blue": "синий",
    "purple": "фиолетовый",
}
ITEMS = {"tram": "трамвай", "trolleybus": "троллейбус"}

JOBS = {
    "phrases/ask_gift": "Скажи мне скорее, что ты хочешь найти под ёлкой?",
    "phrases/reask": "Хо-хо-хо, понял! Так что же ты хочешь в подарок?",
    "phrases/not_heard_1": "Говори громче, дружок, я не расслышал!",
    "phrases/not_understood_1": "Ох, стар я стал, совсем не понял тебя. Скажи ещё раз, что ты хочешь?",
    "phrases/fallback_no_gift": "Хо-хо-хо! Я всё понял, дружок. Что-нибудь хорошее под ёлкой тебе обязательно будет!",
}
for nid, name in NAMES.items():
    JOBS[f"phrases/greeting_{nid}"] = (
        f"Хо-хо-хо! Здравствуй, {name}! Это Дед Мороз. Я звоню тебе с Северного полюса!"
    )

gifts, matching_c, matching_i = {}, {}, {}
for cid, c in COLORS.items():
    matching_c[cid] = [c, c[:-1] + "его", c[:-1] + "ий"]
    for iid, i in ITEMS.items():
        key = f"{cid}_{iid}"
        matching_i.setdefault(iid, [i, i + "чик"])
        gifts[key] = {
            "check": f"gifts/check_{key}.wav",
            "final": f"gifts/final_{key}.wav",
        }
        JOBS[f"gifts/check_{key}"] = (
            f"Хо-хо-хо! Значит, ты хочешь {c} {i}? Скажи да или нет!"
        )
        JOBS[f"gifts/final_{key}"] = (
            f"Ну вот и отлично! Будет тебе {c} {i} под ёлкой! Слушайся родителей и веди себя хорошо. До встречи на празднике! Хо-хо-хо!"
        )

manifest = {
    "version": VERSION,
    "config": {"listen_timeout_ms": 10000, "max_listen_attempts": 2},
    "nodes": {
        "greeting": {
            "play": [f"phrases/greeting_{nid}.wav" for nid in NAMES],
            "name_dependent": True,
            "next": "ask_gift",
        },
        "ask_gift": {
            "play": ["phrases/ask_gift.wav"],
            "listen": "gift",
            "next": {
                "gift_named": "confirm",
                "silence": "not_heard",
                "unknown": "not_understood",
            },
        },
        "confirm": {
            "gift_audio": "check",
            "listen": "yes_no",
            "next": {"yes": "final", "no": "reask", "unknown": "confirm"},
        },
        "final": {"gift_audio": "final", "end_call": True},
        "reask": {
            "play": ["phrases/reask.wav"],
            "listen": "gift",
            "next": {"gift_named": "confirm", "silence": "not_heard"},
        },
        "not_heard": {
            "play": ["phrases/not_heard_1.wav"],
            "listen": "gift",
            "next": {"gift_named": "confirm", "silence": "give_up"},
        },
        "not_understood": {
            "play": ["phrases/not_understood_1.wav"],
            "listen": "gift",
            "next": {"gift_named": "confirm", "silence": "give_up"},
        },
        "give_up": {"play": ["phrases/fallback_no_gift.wav"], "end_call": True},
    },
    "gifts": gifts,
    "matching": {"colors": matching_c, "items": matching_i},
}

SPEAKER_WAV = "voice/sample.wav"
PITCH_FACTOR = 0.875  # <1 = ниже и медленнее (эффект деда); 0.9 мягче, 0.8 басовитее
PAUSE_S = 0.35  # пауза между предложениями, секунды


print("загружаю XTTS-v2 (первый раз скачает ~1.8 ГБ)...")
tts = TTS("tts_models/multilingual/multi-dataset/xtts_v2")


def split_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def wave_read(path):
    with wave.open(str(path), "rb") as wf:
        rate = wf.getframerate()
        data = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
    return rate, data.astype(np.float32) / 32767.0


def gen(key, text):
    path = OUT / f"{key}.wav"
    path.parent.mkdir(parents=True, exist_ok=True)

    # XTTS надёжнее справляется с короткими фразами — синтезируем по предложениям
    parts = []
    for s in split_sentences(text):
        tmp = OUT / "_tmp.wav"
        tts.tts_to_file(
            text=s, speaker_wav=SPEAKER_WAV, language="ru", file_path=str(tmp)
        )
        rate, data = wave_read(tmp)
        if data is None or len(data) == 0:
            raise RuntimeError(f"пустой фрагмент для {key}: {s}")
        parts.append((rate, data))

    # склейка предложений с паузами
    rate = parts[0][0]
    pause = np.zeros(int(rate * PAUSE_S), dtype=np.float32)
    full = []
    for i, (_, data) in enumerate(parts):
        full.append(data)
        if i < len(parts) - 1:
            full.append(pause)
    audio = np.concatenate(full)

    # трюк с шапкой WAV: данные 24 кГц записываем с частотой ниже —
    # голос звучит медленнее и ниже, эффект «старшего деда»
    pcm = (np.clip(audio, -1, 1) * 32767).astype("int16")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(rate * PITCH_FACTOR))
        wf.writeframes(pcm.tobytes())


for k, t in JOBS.items():
    gen(k, t)
    print("ok:", k)

(OUT / "_tmp.wav").unlink(missing_ok=True)

(OUT / "manifest.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8"
)
print("готово:", len(JOBS), "файлов + manifest.json")
