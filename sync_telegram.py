import os
import re
import json
import asyncio
import requests
from datetime import datetime
from telethon import TelegramClient
from telethon.sessions import StringSession

CHANNEL = os.environ.get("TG_CHANNEL", "avtosled21")
API_ID = int(os.environ["TG_API_ID"])
API_HASH = os.environ["TG_API_HASH"]
SESSION = os.environ["TG_SESSION"]
LIMIT = int(os.environ.get("TG_LIMIT", "1500"))

PHOTOS_DIR = os.path.join("docs", "photos")
TEMPLATE_PATH = os.path.join("templates", "catalog_template.html")
OUTPUT_HTML = os.path.join("docs", "index.html")
DATA_JSON = os.path.join("docs", "cars.json")

CANON_BRANDS = [
    ("Mercedes-Benz", ["mercedes-benz", "mercedes"]),
    ("Volkswagen", ["volkswagen", "vw", "lamando"]),
    ("Hyundai", ["hyundai", "huyndai"]),
    ("Toyota", ["toyota"]),
    ("Audi", ["audi"]),
    ("BMW", ["bmw"]),
    ("Kia", ["kia"]),
    ("Honda", ["honda"]),
    ("Mazda", ["mazda"]),
    ("Nissan", ["nissan"]),
    ("Skoda", ["skoda"]),
    ("Chevrolet", ["chevrolet"]),
    ("Changan", ["changan"]),
    ("Geely", ["geely"]),
    ("Chery", ["chery"]),
    ("Haval", ["haval"]),
    ("Exeed", ["exeed"]),
    ("Jetour", ["jetour"]),
    ("LiXiang", ["lixiang"]),
    ("Zeekr", ["zeekr"]),
    ("BYD", ["byd", "build your dreams"]),
    ("Voyah", ["voyah"]),
    ("Jetta", ["jetta"]),
    ("Ford", ["ford"]),
    ("Porsche", ["porsche"]),
    ("Lexus", ["lexus"]),
    ("Volvo", ["volvo"]),
    ("Mitsubishi", ["mitsubishi"]),
    ("Subaru", ["subaru"]),
    ("Renault", ["renault"]),
    ("Mini", ["mini"]),
    ("GAC", ["gac"]),
    ("Qiyuan", ["qiyuan"]),
    ("Wuling", ["wuling"]),
    ("iCAR", ["icar"]),
    ("Baizhi", ["baizhi"]),
    ("BAW", ["baw"]),
]


def fetch_cbr_cny_rate():
    try:
        r = requests.get("https://www.cbr-xml-daily.ru/daily_json.js", timeout=15)
        r.raise_for_status()
        val = r.json()["Valute"]["CNY"]["Value"]
        nominal = r.json()["Valute"]["CNY"].get("Nominal", 1)
        return round(float(val) / float(nominal), 4)
    except Exception as e:
        print("CBR rate fallback used:", e)
        return 12.36


def extract_short_model(brand, full_model):
    m = re.sub(r"^" + re.escape(brand) + r"\s*", "", full_model, flags=re.I).strip()
    if brand == "BYD":
        m = re.sub(r"^BUILD YOUR DREAMS\s*", "", m, flags=re.I).strip()
    m = re.sub(r"\b20[12]\d\b.*$", "", m).strip()
    m = re.sub(
        r"\b(года|версия|edition|package|lux|pro|max\+?|ultra|comfort|dsg|cvt|tsi|tfsi|4wd|awd|fwd|4matic|xdrive|sdrive|quattro|phev|r-line|n-line|m\s+package|cool-hot|beyond|premium|luxury|diamond|urban|guochao|sportback)\b.*$",
        "",
        m,
        flags=re.I,
    ).strip()
    m = re.sub(r"\b\d\.\d[lt]?\b.*$", "", m, flags=re.I).strip()
    m = re.sub(r"\b\d{2,3}\s*(?:tsi|tfsi|kwh|km|км)\b.*$", "", m, flags=re.I).strip()
    parts = [p for p in m.split() if p not in ("-", "—", "/")]
    if not parts:
        return full_model[:25]
    res = (
        " ".join(parts[:2])
        if len(parts) > 1
        and parts[1].upper()
        in (
            "XR", "L", "PRO", "PLUS", "MAX", "SUPER", "BEAR", "FREE", "AIR",
            "XINGYUAN", "A06", "Q05", "Q5", "3", "5", "6", "K3", "K5", "VS5",
            "VA3", "VS7", "UNI-Z", "UNI-K", "UNI-V", "MONZA", "CR-V", "XR-V",
            "HR-V", "CX-4", "CX-5", "CX-30", "CX-50", "RAV4", "T-ROC", "T-CROSS",
        )
        else parts[0]
    )
    if len(parts) >= 2 and (
        parts[0].lower() in ("galaxy", "arrizo", "santa", "grand", "land", "range", "big", "a", "c", "e", "s", "x")
        or parts[1].lower() in ("pro", "plus", "l", "xr", "max", "sport", "cross")
    ):
        res = " ".join(parts[:2])
    res = res.strip(".,!:- ")
    norm_map = {
        "a3 l": "A3L", "a3l": "A3L", "a3": "A3",
        "q2": "Q2L", "q2l": "Q2L",
        "t-roc": "T-ROC", "t-cross": "T-Cross",
        "bz3x": "bZ3X", "yaris": "Yaris",
        "x1l": "X1", "x1li": "X1", "3": "3-Series", "320li": "3-Series",
    }
    return norm_map.get(res.lower(), res)


async def main():
    os.makedirs(PHOTOS_DIR, exist_ok=True)
    current_rate = fetch_cbr_cny_rate()
    print(f"Current CBR CNY/RUB rate: {current_rate}")

    # Load existing post rates if present
    existing_rates = {}
    if os.path.exists(DATA_JSON):
        try:
            for item in json.load(open(DATA_JSON, "r", encoding="utf-8")):
                existing_rates[item["id"]] = item.get("post_rate", current_rate)
        except Exception:
            pass

    async with TelegramClient(StringSession(SESSION), API_ID, API_HASH) as client:
        entity = await client.get_entity(CHANNEL)
        messages = await client.get_messages(entity, limit=LIMIT)

        # Group albums by grouped_id (oldest message id in group = first photo)
        albums = {}
        msg_by_id = {}
        for msg in messages:
            msg_by_id[msg.id] = msg
            if msg.grouped_id and msg.photo:
                albums.setdefault(msg.grouped_id, []).append(msg)
        for gid in albums:
            albums[gid].sort(key=lambda m: m.id)

        # Collect reply overrides (sold / price cut)
        status_overrides = {}
        price_overrides = {}
        for msg in messages:
            if not msg.reply_to or not msg.message:
                continue
            target_id = msg.reply_to.reply_to_msg_id
            tl = msg.message.lower()
            if any(k in tl for k in ["продан", "выкуплен", "забронирован"]):
                status_overrides[target_id] = "Бронь / Выкуплен" if ("брон" in tl or "выкуп" in tl) else "Продан"
            if "цена снижена" in tl or "со скидкой" in tl:
                pm = re.search(r"(\d[\d\.\s]{5,})\s*(?:₽|руб)", msg.message, re.I)
                if pm:
                    val = int(re.sub(r"[^\d]", "", pm.group(1)))
                    if val > 400000:
                        price_overrides[target_id] = (val, msg.date.strftime("%Y-%m-%d"))

        cars = []
        for msg in messages:
            if msg.reply_to or not msg.message:
                continue
            text = msg.message.strip()
            tl = text.lower()
            price_matches = re.findall(r"(\d[\d\.\s]{4,})\s*(?:₽|руб)", text, re.I)
            if not price_matches:
                continue
            if any(k in tl for k in ["выдали ", "для нашего клиента", "нашего клиента", "клиентк", "обошелс", "обошлас", "вышла за", "вышел за", "уже на подъемнике", "топ три автомобиля", "топ-3", "подборку из трех"]):
                continue
            if not any(k in tl for k in ["уссурийск", "владивосток", "под ключ", "пробег", "год выпуска", "лошад", "л.с", "квт", "киловатт"]):
                continue

            parsed_prices = [int(re.sub(r"[^\d]", "", pm)) for pm in price_matches if int(re.sub(r"[^\d]", "", pm)) >= 450000]
            if not parsed_prices:
                continue
            price_rub = parsed_prices[0]
            date_str = msg.date.strftime("%Y-%m-%d")
            status = status_overrides.get(msg.id, "В наличии")
            if msg.id in price_overrides:
                price_rub, date_str = price_overrides[msg.id]

            port = "Владивосток" if "владивосток" in tl else ("Уссурийск" if "уссурийск" in tl else "РФ (под ключ)")

            # Download first photo of album (exterior front)
            photo_msgs = albums.get(msg.grouped_id, [msg] if msg.photo else [])
            photo_paths = []
            for p_msg in photo_msgs[:10]:
                if not p_msg.photo:
                    continue
                fname = f"photo_{p_msg.id}_0.jpg"
                fpath = os.path.join(PHOTOS_DIR, fname)
                if not os.path.exists(fpath):
                    await client.download_media(p_msg.photo, file=fpath)
                photo_paths.append(f"photos/{fname}")

            lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.split("\n") if ln.strip()]
            brand, model = "", ""
            for ln in lines[:20]:
                spaced = re.sub(r"([а-яА-ЯёЁ\]】])([A-Za-z])", r"\1 \2", ln)
                clean_ln = re.sub(r"[^\w\s\-\.\+\/\&а-яА-ЯёЁ]", " ", spaced).strip()
                clean_ln = re.sub(r"\s+", " ", clean_ln)
                for c_brand, aliases in CANON_BRANDS:
                    for al in aliases:
                        m_b = re.search(r"\b" + re.escape(al) + r"\b", clean_ln, re.I)
                        if m_b:
                            brand = c_brand
                            sub = clean_ln[m_b.start():].strip()
                            sub = re.sub(r"^(?:Huyndai|HYUNDAI)\b", "Hyundai", sub, flags=re.I)
                            if al == "lamando":
                                sub = "Volkswagen " + sub
                            sub = re.sub(r"\s+(?:из предыдущего поста|нашего клиента|в наличии|под заказ|со скидкой).*$", "", sub, flags=re.I).strip()
                            model = sub.rstrip("!.,:- ")[:65]
                            break
                    if brand:
                        break
                if brand:
                    break
            if not brand:
                brand, model = "Другое", "Авто из Китая"

            ym = re.search(r"(20[12]\d)\s*(?:год|г\.?\s*в|г\.)", text, re.I) or re.search(r"\b(20[12]\d)\b", model)
            year = int(ym.group(1)) if ym else None
            hp_m = re.search(r"(\d{2,3})\s*(?:л\.?\s*с\.?|лошад)", text, re.I)
            hp = int(hp_m.group(1)) if hp_m else None

            mod_l = (brand + " " + model).lower()
            is_hybrid = "гибрид" in tl or "phev" in tl or "voyah free" in mod_l
            is_ev_kw = bool(re.search(r"(?:электромобиль|электричка|электрокар|элекро|\bэлектро\b|квт|киловатт|kwh|запас хода|электродвигател|привод[】\]]?\s*электрическ)", tl))
            is_ev_model = bool(re.search(r"(?:\bicar\b|\bzeekr\b|\bbaizhi\b|\bbz3|\bbz4|\bdolphin\b|\bxingyuan\b|\bqiyuan\b|\ba06\s*510|\ba06\s*630|\bq0?5\s*max|\bq5\s*506|\bid\.[346]|\be-?tron\b)", mod_l))
            is_ev = (is_ev_kw or is_ev_model) and not is_hybrid and "бензин" not in tl and "дизел" not in tl and "tsi" not in tl and "tfsi" not in tl

            eng_m = re.search(r"\b([0-5](?:[.,]\d)?)\s*(?:л\b|литр|l\b|tsi|tfsi|gdi|mpi|турбо)", text, re.I)
            if is_ev:
                fuel_type = "Электро"
                kw_m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:квт/?ч|kwh)", tl)
                kw_pow = re.search(r"(\d{2,3})\s*(?:квт\b|киловатт)", tl)
                engine = f"Электро ({kw_m.group(1)} кВт·ч)" if kw_m else (f"Электро ({kw_pow.group(1)} кВт)" if kw_pow else "Электро")
            elif is_hybrid:
                fuel_type = "Гибрид"
                disp = eng_m.group(1).replace(",", ".") if eng_m else ""
                if disp and "." not in disp: disp += ".0"
                engine = f"Гибрид {disp}".strip()
            elif "дизел" in tl:
                fuel_type = "Дизель"
                disp = eng_m.group(1).replace(",", ".") if eng_m else ""
                if disp and "." not in disp: disp += ".0"
                turbo = " турбо" if ("турбо" in tl or "tdi" in tl) else ""
                engine = f"Дизель {disp}{turbo}".strip()
            else:
                fuel_type = "Бензин"
                disp = eng_m.group(1).replace(",", ".") if eng_m else ""
                if disp and "." not in disp: disp += ".0"
                turbo = " турбо" if ("турбо" in tl or "tsi" in tl or "tfsi" in tl) else ""
                engine = f"Бензин {disp}{turbo}".strip() if disp else "Бензин"

            if "без пробега" in tl or re.search(r"\b0[\.\s]?000\s*км", tl):
                mileage, mileage_km = "Новый (0 км)", 0
            else:
                mm2 = re.search(r"(\d{1,3}[\.\s]?\d{3})\s*(?:км\s*)?пробег", text, re.I) or re.search(r"пробег\s*[:\-—]?\s*(\d{1,3}[\.\s]?\d{3})", text, re.I) or re.search(r"(\d{1,3}[\.\s]?\d{3})\s*км", text, re.I)
                if mm2:
                    km_num = int(re.sub(r"[^\d]", "", mm2.group(1)))
                    mileage_km = km_num
                    mileage = f"{km_num:,} км".replace(",", " ")
                else:
                    mileage_km, mileage = None, ""

            drive = "Полный" if any(k in tl for k in ["полный", "4wd", "awd", "quattro", "xdrive", "4motion"]) else ("Задний" if "задний" in tl else ("Передний" if "передний" in tl else ""))
            trim_m = re.search(r"Комплектация\s*[—\-:]\s*([^\n]+)", text, re.I)
            highlights = trim_m.group(1).strip() if trim_m else ""
            if len(highlights) > 120:
                highlights = highlights[:117] + "..."

            cars.append({
                "id": msg.id,
                "url": f"https://t.me/{CHANNEL}/{msg.id}",
                "date": date_str,
                "post_rate": existing_rates.get(msg.id, current_rate),
                "brand": brand,
                "model": model,
                "model_short": extract_short_model(brand, model),
                "year": year,
                "fuel_type": fuel_type,
                "engine": engine,
                "hp": hp,
                "mileage": mileage,
                "mileage_km": mileage_km,
                "drive": drive,
                "highlights": highlights,
                "price_rub": price_rub,
                "port": port,
                "status": status,
                "photo": photo_paths[0] if photo_paths else "",
                "photos": photo_paths,
            })

    cars.sort(key=lambda x: x["id"], reverse=True)
    with open(DATA_JSON, "w", encoding="utf-8") as f:
        json.dump(cars, f, ensure_ascii=False, indent=2)

    tpl = open(TEMPLATE_PATH, "r", encoding="utf-8").read()
    out = tpl.replace("__CARS_JSON__", json.dumps(cars, ensure_ascii=False, separators=(",", ":")))
    out = out.replace("__CURRENT_RATE__", f"{current_rate:.2f}")
    with open(OUTPUT_HTML, "w", encoding="utf-8") as f:
        f.write(out)

    print(f"Synced {len(cars)} cars -> {OUTPUT_HTML}")


if __name__ == "__main__":
    asyncio.run(main())
