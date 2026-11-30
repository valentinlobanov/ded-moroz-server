# gen_audio.py — Silero TTS v5.5 + генерация манифеста
import json, pathlib, re, wave, torch

VERSION = 1
OUT = pathlib.Path("public/audio")

NAMES = {"david": "Давид"}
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

print("загружаю Silero v5.5...")
model, _ = torch.hub.load(
    "snakers4/silero-models",
    "silero_tts",
    language="ru",
    speaker="v5_5_ru",
    trust_repo=True,
)

SPEAKER = "eugene"  # aidar — ниже и глухо; eugene — чёткая дикция, попробуйте оба
RATE = 48000  # реальная частота синтеза
FAKE_RATE = 42000  # частота в шапке файла: ниже 48000 = голос ниже и медленнее
PAUSE_S = 0.35  # пауза между предложениями, секунды


def split_sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text.strip()) if s.strip()]


def gen(key, text):
    path = OUT / f"{key}.wav"
    path.parent.mkdir(parents=True, exist_ok=True)

    pieces = []
    for s in split_sentences(text):
        audio = model.apply_tts(
            text=s, speaker=SPEAKER, sample_rate=RATE, put_accent=True, put_yo=True
        )
        if audio is None or len(audio) == 0:
            raise RuntimeError(f"пустой фрагмент для {key}: {s}")
        pieces.append(audio)

    pause = torch.zeros(int(RATE * PAUSE_S))
    full = []
    for i, p in enumerate(pieces):
        full.append(p)
        if i < len(pieces) - 1:
            full.append(pause)

    audio = torch.cat(full)
    pcm = (audio.numpy() * 32767).astype("int16")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(FAKE_RATE)
        wf.writeframes(pcm.tobytes())


for k, t in JOBS.items():
   gen(k, t)
   print("ok:", k)

(OUT / "manifest.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8"
 )

print("готово:", len(JOBS), "файлов + manifest.json")
