# -*- coding: utf-8 -*-
"""
Генерация аудио «Звонка Деда Мороза» в два эшелона.
Эшелон 1 — атомы, эшелон 2 — сборные check/final.
3 параллельных потока (лимит тарифа — 5 одновременных).
Карта map.json сохраняется потокобезопасно после каждого файла.
Повторный запуск продолжает с места остановки.
"""

import json
import os
import pathlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

from dotenv import load_dotenv
import requests

from phrases import (
    FILLERS,
    ACKS,
    NAME_ATOMS,
    COLOR_ATOMS,
    COLOR_FORMS,
    GENDERS,
    ITEM_ATOMS,
    ITEM_GENDER,
    ITEM_CATEGORY,
    ITEM_MATCHING,
    COLOR_MATCHING,
    YES_NO_MATCHING,
    NAME_MATCHING,
    PHRASE_SETS,
    WRAPPER_SETS,
)

load_dotenv()
API_KEY = os.environ.get("FISH_API_KEY")
assert API_KEY, "FISH_API_KEY не найден в .env"

REFERENCE_ID = "fae6fa8fee9343049eecc1a1ffcb2acb"
MODEL = "s2.1-pro-free"
OUT = pathlib.Path("public/audio")
MAP_PATH = OUT / "map.json"
WORKERS = 5  # одновременных запросов (максимум тарифа — 5)

lock = threading.Lock()  # защита stats/map.json от гонок
stop_event = threading.Event()  # стоп по 402

# --------------------------------------------------------- эшелон 1 -------

JOBS = {f"fillers/{k}": v for k, v in FILLERS.items()}
JOBS.update({f"acks/{k}": v for k, v in ACKS.items()})
JOBS.update({f"names/{k}": v for k, v in NAME_ATOMS.items()})
JOBS.update({f"colors/{k}": v for k, v in COLOR_ATOMS.items()})
JOBS.update({f"items/{k}": v[0] for k, v in ITEM_ATOMS.items()})
for key, texts in PHRASE_SETS.items():
    for i, text in enumerate(texts, 1):
        JOBS[f"phrases/{key}_{i}"] = text
for key, texts in WRAPPER_SETS.items():
    for i, text in enumerate(texts, 1):
        JOBS[f"wrappers/{key}_{i}"] = text

# --------------------------------------------------------- эшелон 2 -------

COMBINED = {}
for vid, (item, g, _cat) in ITEM_ATOMS.items():
    for cid, forms in COLOR_FORMS.items():
        adj = forms[GENDERS.index(g)]
        key = f"{vid}_{cid}"
        COMBINED[f"gifts/check_{key}"] = f"Значит, {adj} {item}? Скажи да или нет!"
        COMBINED[f"gifts/final_{key}"] = (
            f"Отлично! {adj.capitalize()} {item} будет под ёлкой! Хо-хо-хо!"
        )

# ------------------------------------------------------------- манифест ---


def pv(key, n=4):
    """play_variants: список наборов по одному файлу фразы."""
    return [[f"phrases/{key}_{i}.wav"] for i in range(1, n + 1)]


def wv(key, n=4):
    """Массив вариантов обёртки для конструктора."""
    return [f"wrappers/{key}_{i}.wav" for i in range(1, n + 1)]


def gift_ctor(open_key, close_key, close_many):
    """Одна обёртка на весь список: открытие, подарки через «и», закрытие."""
    return {
        "open": wv(open_key),
        "color": True,
        "item": True,
        "join": wv("and", 2),
        "close": wv(close_key),
        "close_many": wv(close_many),
    }


manifest = {
    "version": 11,
    "mode": "constructor",
    "child_name": "давид_b",
    "config": {
        "start": "greeting",
        "fallback": "give_up",
        "lang": "ru-RU",
        "max_depth": 60,
        "max_gifts": 2,
        "gift_pause_ms": 1200,
        "listen_timeout_ms": 10000,
        "max_listen_attempts": 2,
        "filler_interval_ms": 3500,
    },
    "ui": {
        "title": "Звонок Деда Мороза",
        "caller": "Дед Мороз",
        "subtitle": "Северный полюс",
        "ended": "Звонок завершён!",
        "captions": {
            "greeting_hi": "Хо-хо-хо!",
            "ask_name_2": "Повтори, как тебя зовут?",
            "ask_name": "А как тебя зовут?",
            "name_ack": "Красивое имя!",
            "greeting_body_2": "Тогда слушай внимательно",
            "greeting_body": "Это Дед Мороз!",
            "ask_letter": "Письмо уже отправил?",
            "announce_2": "Слушаю тебя",
            "announce": "Слушаю тебя",
            "ask_gift_2": "А ещё что-нибудь?",
            "ask_gift": "Какой подарок хочешь?",
            "ask_color": "А какого цвета?",
            "check_open": "Правильно?",
            "final_open": "Будет под ёлкой!",
            "closing_open": "До встречи!",
            "reask": "Давай ещё раз",
            "not_heard": "Не расслышал",
            "not_understood": "Не понял",
            "give_up": "Ладно, я сам угадаю",
            "game_intro": "Поиграем?",
            "game_praise": "Молодец!",
        },
    },
    "nodes": {
        "greeting": {
            "play_variants": pv("greeting_hi"),
            "next": "ask_name",
        },
        "ask_name": {
            "play_variants": pv("ask_name"),
            "listen": "name",
            "next": {
                "name": "name_ack",
                "silence": "not_heard_name",
                "unknown": "not_heard_name",
            },
        },
        "not_heard_name": {
            "play_variants": pv("ask_name_2"),
            "listen": "name",
            "next": {
                "name": "name_ack",
                "silence": "name_fallback",
                "unknown": "name_fallback",
            },
        },
        "name_fallback": {
            # имя не расслышали дважды — остаётся дефолтное из config.child_name
            "play": ["fillers/hohho.wav"],
            "next": "greeting_body",
        },
        "name_ack": {
            "play_variants": [
                [f"phrases/name_ack_{i}.wav", "names/{child_name}.wav"]
                for i in range(1, 5)
            ],
            "next": "greeting_body",
        },
        "greeting_body": {
            "play_variants": pv("greeting_body"),
            "next": "ask_letter",
        },
        "ask_letter": {
            "play_variants": pv("ask_letter"),
            "listen": "yes_no",
            "next": {
                "yes": "greeting_body_2",
                "no": "announce",
                "silence": "announce",  # не расслышали — обычный путь, безопасно
                "unknown": "announce",
            },
        },
        "greeting_body_2": {
            "play_variants": pv("greeting_body_2"),
            "next": "announce_2",
        },
        "announce_2": {
            "play_variants": pv("announce_2"),
            "next": "ask_gift",
        },
        "announce": {
            "play_variants": pv("announce"),
            "next": "ask_gift",
        },
        "ask_gift": {
            "play_variants": pv("ask_gift"),
            "listen": "gift",
            "next": {
                "gift": "confirm",
                "gift_many": "confirm",
                "gift_only": "ask_color",
                "need_color": "ask_color",
                "too_many": "too_many",
                "silence": "not_heard",
                "unknown": "not_understood",
            },
        },
        "ask_color": {
            "ack": ["acks/ack_remember.wav"],
            "play_variants": [
                ["items/{item}.wav", f"phrases/ask_color_{i}.wav"] for i in range(1, 5)
            ],
            "listen": "color",
            "color_index": "missing",
            "next": {
                "color": "confirm",
                "need_color": "ask_color",
                "silence": "not_heard",
                "unknown": "not_understood",
            },
        },
        "ask_gift_2": {
            "play_variants": pv("ask_gift_2"),
            "listen": "gift",
            "gift_index": 2,
            "next": {
                "gift": "confirm_2",
                "gift_many": "confirm_2",
                "gift_only": "ask_color",
                "need_color": "ask_color",
                "duplicate": "duplicate",
                "too_many": "too_many",
                "silence": "final",
                "unknown": "final",
            },
        },
        "ask_color_2": {
            "ack": ["acks/ack_remember.wav"],
            "play_variants": [
                ["items/{item}.wav", f"phrases/ask_color_{i}.wav"] for i in range(1, 5)
            ],
            "listen": "color",
            "color_index": "missing",
            "next": {
                "color": "confirm_2",
                "need_color": "ask_color",
                "silence": "final",
                "unknown": "final",
            },
        },
        "confirm_2": {
            "combined": "gifts/check_{item}_{color}.wav",
            "constructor": gift_ctor("check_open", "check_close", "check_close_many"),
            "listen": "yes_no",
            "ack_many": ["acks/ack_great.wav", "acks/ack_vot_drug.wav", "acks/ack_young.wav"],
            "next": {
                "yes": "final",
                "yes_full": "final",
                "no": "ask_gift_2",
                "unknown": "final",
            },
        },
        "confirm": {
            "combined": "gifts/check_{item}_{color}.wav",
            "constructor": gift_ctor("check_open", "check_close", "check_close_many"),
            "listen": "yes_no",
            "ack_many": ["acks/ack_great.wav", "acks/ack_vot_drug.wav", "acks/ack_young.wav"],
            "next": {
                "yes": "ask_gift_2",
                "yes_full": "final",
                "no": "reask",
                "unknown": "not_understood",
            },
        },
        "final": {
            "ack": ["fillers/hohho.wav"],
            "ack_many": ["acks/ack_great.wav", "acks/ack_write.wav", "acks/ack_good.wav"],
            "combined": "gifts/final_{item}_{color}.wav",
            "constructor": gift_ctor("final_open", "final_close", "final_close_many"),
            "next": "closing",
        },
        "closing": {
            "play_variants": [
                [
                    f"phrases/closing_open_{i}.wav",
                    "names/{child_name}.wav",
                    "fillers/hohho.wav",
                ]
                for i in range(1, 5)
            ],
            "end_call": True,
        },
        "reask": {
            "ack": ["acks/ack_really.wav"],
            "play_variants": pv("reask"),
            "listen": "gift",
            "next": {"gift": "confirm", "gift_only": "ask_color", "silence": "give_up"},
        },
        "not_heard": {
            "play_variants": pv("not_heard_1"),
            "listen": "gift",
            "next": {
                "gift": "confirm",
                "gift_only": "ask_color",
                "silence": "not_heard_2",
                "unknown": "not_understood",
            },
        },
        "not_heard_2": {
            "play_variants": pv("not_heard_2"),
            "listen": "gift",
            "next": {
                "gift": "confirm",
                "gift_only": "ask_color",
                "silence": "give_up",
                "unknown": "not_understood",
            },
        },
        "not_understood": {
            "play_variants": pv("not_understood_1"),
            "listen": "gift",
            "next": {
                "gift": "confirm",
                "gift_only": "ask_color",
                "silence": "not_understood_2",
            },
        },
        "not_understood_2": {
            "play_variants": pv("not_understood_2"),
            "listen": "gift",
            "next": {"gift": "confirm", "gift_only": "ask_color", "silence": "give_up"},
        },
        "give_up": {"play_variants": pv("give_up"), "end_call": True},
        "too_many": {
            "caption": "Запишу первые два!",
            "play_variants": pv("too_many"),
            "next": "confirm",
        },
        "duplicate": {
            "caption": "Это ты уже заказал!",
            "play_variants": pv("duplicate"),
            "next": "ask_gift_2",
        },
        "game_intro": {
            "play_variants": pv("game_intro"),
            "listen": "yes_no",
            "next": {"yes": "game_praise", "no": "closing", "unknown": "closing"},
        },
        "game_praise": {
            "play_variants": pv("game_praise"),
            "next": "closing",
        },
    },
    "fillers": [f"fillers/{k}.wav" for k in FILLERS],
    "acks": {k: f"acks/{k}.wav" for k in ACKS},
    "names": {k: f"names/{k}.wav" for k in NAME_ATOMS},
    "colors": {ck: {g: f"colors/{g}_{ck}.wav" for g in GENDERS} for ck in COLOR_FORMS},
    "items": {k: f"items/{k}.wav" for k in ITEM_ATOMS},
    "gender": ITEM_GENDER,
    "categories": ITEM_CATEGORY,
    "matching": {
        "names": NAME_MATCHING,
        "colors": COLOR_MATCHING,
        "items": ITEM_MATCHING,
        "yes_no": YES_NO_MATCHING,
    },
}

# ------------------------------------------------------------ генерация ---

session = requests.Session()
headers = {
    "Authorization": f"Bearer {API_KEY}",
    "model": MODEL,
    "Content-Type": "application/json",
}


def save_map(stats):
    with lock:
        MAP_PATH.write_text(json.dumps(stats, ensure_ascii=False, indent=2), "utf-8")


def gen(key, text, stats):
    path = OUT / f"{key}.wav"
    entry = {"status": "missing", "gen_time_sec": None, "size_bytes": None}
    if path.exists():
        entry["status"] = "skip"
        entry["size_bytes"] = path.stat().st_size
        with lock:
            stats[key] = entry
        return True
    if stop_event.is_set():
        return False

    path.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    for attempt in (1, 2, 3):
        try:
            r = session.post(
                "https://api.fish.audio/v1/tts",
                headers=headers,
                json={"text": text, "reference_id": REFERENCE_ID, "format": "wav"},
                timeout=120,
            )
        except requests.RequestException as e:
            print(f"сеть ({key}), попытка {attempt}: {e}")
            time.sleep(3)
            continue
        if r.status_code == 429:
            wait = 20 * attempt
            print(f"лимит, жду {wait} сек ({key})...")
            time.sleep(wait)
            continue
        if r.status_code == 402:
            stop_event.set()
            print("402: бесплатная модель закрыта. Стоп, прогресс сохранён.")
            with lock:
                stats[key] = entry
            return False
        if not r.ok:
            print(f"ошибка {r.status_code} ({key}):", r.text[:300])
            time.sleep(3)
            continue
        path.write_bytes(r.content)
        elapsed = round(time.perf_counter() - t0, 1)
        entry.update(
            {"status": "ok", "gen_time_sec": elapsed, "size_bytes": path.stat().st_size}
        )
        with lock:
            stats[key] = entry
        print(f"ok: {key} за {elapsed} сек")
        return True
    print("НЕ УДАЛОСЬ:", key)
    with lock:
        stats[key] = entry
    return False


def run_phase(jobs, stats, phase_name):
    ok = 0
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        futures = {ex.submit(gen, k, t, stats): k for k, t in jobs.items()}
        for f in as_completed(futures):
            try:
                if f.result():
                    ok += 1
            except Exception as e:
                print(f"поток упал ({futures[f]}): {e}")
            save_map(stats)  # прогресс пишем после каждого завершённого файла
            if stop_event.is_set():
                break
    print(f"{phase_name}: {ok}/{len(jobs)}")
    return ok, len(jobs)


stats = {}
if MAP_PATH.exists():
    stats = json.loads(MAP_PATH.read_text("utf-8"))

n1 = n2 = t1 = t2 = 0
try:
    n1, t1 = run_phase(JOBS, stats, "эшелон 1")
    if n1 == t1 and not stop_event.is_set():
        n2, t2 = run_phase(COMBINED, stats, "эшелон 2")
    else:
        print("эшелон 1 не завершён — сборные пропущены, запустите снова")
finally:
    save_map(stats)
    missing = [k for k, v in stats.items() if v["status"] == "missing"]
    if not missing:
        manifest["gifts_combined"] = {
            f"{k}.wav": f"{k}.wav" for k in COMBINED if (OUT / f"{k}.wav").exists()
        }
        (OUT / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2), "utf-8"
        )
        print(f"манифест v{manifest['version']} опубликован")
    else:
        print("манифест НЕ обновлён — аудио сгенерированы не все:")
        print(", ".join(missing[:20]))
        print("запустите скрипт снова, он продолжит с места остановки")


missing = [k for k, v in stats.items() if v["status"] == "missing"]
print(f"итог: эшелон 1 {n1}/{t1}, эшелон 2 {n2}/{t2}, записей в карте {len(stats)}")
if missing:
    print("НЕ ХВАТАЕТ:", ", ".join(missing[:20]))
