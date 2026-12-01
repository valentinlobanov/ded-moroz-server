# -*- coding: utf-8 -*-
import json
from phrases import (
    PHRASES,
    FILLERS,
    ACKS,
    WRAPPERS,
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
)

AUDIO_BASE = "https://ВАШ-ХОСТ/audio"  # тот же, что в .env клиента
MANIFEST_VERSION = 7  # поднять после добавления фраз ask_name


def build_manifest() -> dict:
    m = {
        "version": MANIFEST_VERSION,
        "audio_base": AUDIO_BASE,
        "phrases": {k: f"phrases/{k}.wav" for k in PHRASES},
        "fillers": {k: f"fillers/{k}.wav" for k in FILLERS},
        "acks": {k: f"acks/{k}.wav" for k in ACKS},
        "wrappers": {k: f"wrappers/{k}.wav" for k in WRAPPERS},
        "names": {k: f"names/{k}.wav" for k in NAME_ATOMS},
        "colors": {k: f"colors/{k}.wav" for k in COLOR_ATOMS},
        "items": {k: f"items/{k}.wav" for k in ITEM_ATOMS},
        # род предмета нужен клиенту, чтобы собрать цвет-файл (f_red для «пожарной машины»)
        "item_gender": ITEM_GENDER,
        # единые словари матчинга: ключ → формы
        "matching": {
            "names": NAME_MATCHING,
            "colors": COLOR_MATCHING,
            "items": ITEM_MATCHING,
            "yes_no": YES_NO_MATCHING,
        },
    }
    # контроль соответствия перед выкладкой
    for k in COLOR_MATCHING:
        assert k in COLOR_FORMS, f"COLOR_MATCHING: неизвестный цвет {k}"
    for k in ITEM_MATCHING:
        assert k in ITEM_ATOMS, f"ITEM_MATCHING: неизвестный предмет {k}"
    return m


if __name__ == "__main__":
    m = build_manifest()
    with open("manifest.json", "w", encoding="utf-8") as f:
        json.dump(m, f, ensure_ascii=False, indent=2)
    print(
        f"manifest v{m['version']}: phrases={len(m['phrases'])}, names={len(m['names'])}, items={len(m['items'])}"
    )
    conf = {w: ks for w, ks in NAME_MATCHING.items() if len(ks) > 1}
    if conf:
        print("Омонимы:", conf)
