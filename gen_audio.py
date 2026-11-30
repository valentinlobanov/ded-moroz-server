# gen_audio.py  →  pip install edge-tts
import asyncio, json, pathlib, edge_tts

VOICE, PITCH, RATE = "ru-RU-DmitryNeural", "-25Hz", "-12%"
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
    matching_c[cid] = [
        c,
        c[:-1] + "его",
        c[:-1] + "ий",
    ]  # синий/синего — грубая форма, ASR склоняет
    for iid, i in ITEMS.items():
        key = f"{cid}_{iid}"
        matching_i.setdefault(iid, [i, i + "чик"])
        gifts[key] = {
            "check": f"gifts/check_{key}.mp3",
            "final": f"gifts/final_{key}.mp3",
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
            "play": [f"phrases/greeting_{nid}.mp3" for nid in NAMES],
            "name_dependent": True,
            "next": "ask_gift",
        },
        "ask_gift": {
            "play": ["phrases/ask_gift.mp3"],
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
            "play": ["phrases/reask.mp3"],
            "listen": "gift",
            "next": {"gift_named": "confirm", "silence": "not_heard"},
        },
        "not_heard": {
            "play": ["phrases/not_heard_1.mp3"],
            "listen": "gift",
            "next": {"gift_named": "confirm", "silence": "give_up"},
        },
        "not_understood": {
            "play": ["phrases/not_understood_1.mp3"],
            "listen": "gift",
            "next": {"gift_named": "confirm", "silence": "give_up"},
        },
        "give_up": {"play": ["phrases/fallback_no_gift.mp3"], "end_call": True},
    },
    "gifts": gifts,
    "matching": {"colors": matching_c, "items": matching_i},
}


async def gen(key, text):
    path = OUT / f"{key}.mp3"
    path.parent.mkdir(parents=True, exist_ok=True)
    await edge_tts.Communicate(text, VOICE, pitch=PITCH, rate=RATE).save(str(path))


asyncio.run(asyncio.gather(*(gen(k, t) for k, t in JOBS.items())))
(OUT / "manifest.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8"
)
print("готово:", len(JOBS), "файлов + manifest.json")
