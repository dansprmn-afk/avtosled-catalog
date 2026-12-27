import os
import re
import json
import requests
from datetime import datetime

BOT_TOKEN = os.environ["TG_BOT_TOKEN"].strip()
CHANNEL = os.environ.get("TG_CHANNEL", "avtosled21").lstrip("@")
API_BASE = f"https://api.telegram.org/bot{BOT_TOKEN}"
FILE_BASE = f"https://api.telegram.org/file/bot{BOT_TOKEN}"

PHOTOS_DIR = os.path.join("docs", "photos")
DATA_JSON = os.path.join("docs", "cars.json")
STATE_JSON = os.path.join("docs", "bot_state.json")
TEMPLATE_PATH = os.path.join("templates", "catalog_template.html")
OUTPUT_HTML = os.path.join("docs", "index.html")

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


def download_bot_photo(file_id, msg_id):
    os.makedirs(PHOTOS_DIR, exist_ok=True)
    fname = f"photo_{msg_id}_0.jpg"
    fpath = os.path.join(PHOTOS_DIR, fname)
    if os.path.exists(fpath):
        return f"photos/{fname}"
    r = requests.get(f"{API_BASE}/getFile", params={"file_id": file_id}, timeout=15).json()
    if not r.get("ok"):
        return ""
    file_path = r["result"]["file_path"]
    img = requests.get(f"{FILE_BASE}/{file_path}", timeout=30)
    if img.status_code == 200:
        with open(fpath, "wb") as f:
            f.write(img.content)
        return f"photos/{fname}"
    return ""


def parse_post(msg, photo_paths, current_rate):
    text = (msg.get("text") or msg.get("caption") or "").strip()
    if not text:
        return None
    tl = text.lower()
    price_matches = re.findall(r"(\d[\d\.\s]{4,})\s*(?:₽|руб)", text, re.I)
    if not price_matches:
        return None
    if any(k in tl for k in ["выдали ", "для нашего клиента", "нашего клиента", "клиентк", "обошелс", "обошлас", "вышла за", "вышел за", "уже на подъемнике", "топ три автомобиля", "топ-3", "подборку из трех"]):
        return None
    if not any(k in tl for k in ["уссурийск", "владивосток", "под ключ", "пробег", "год выпуска", "лошад", "л.с", "квт", "киловатт"]):
        return None
    parsed_prices = [int(re.sub(r"[^\d]", "", pm)) for pm in price_matches if int(re.sub(r"[^\d]", "", pm)) >= 450000]
    if not parsed_prices:
        return None

    price_rub = parsed_prices[0]
    date_str = datetime.utcfromtimestamp(msg["date"]).strftime("%Y-%m-%d")
    city_delivery_patterns = [
        r"до\s+чебоксар",
        r"до\s+москв",
        r"до\s+казан",
        r"до\s+спб",
        r"до\s+питер",
        r"до\s+санкт-?петербург",
        r"до\s+нижнего",
        r"до\s+вашего\s+города",
        r"до\s+города\s+клиента",
        r"с\s+доставкой\s+до\s+города",
        r"уже\s+с\s+доставкой",
        r"доставка\s+включена",
        r"включая\s+доставку",
        r"цена\s+до\s+города",
    ]
    has_city_delivery = any(re.search(pat, tl) for pat in city_delivery_patterns)
    if has_city_delivery:
        includes_delivery = True
        if re.search(r"до\s+чебоксар", tl):
            port = "Чебоксары"
        elif re.search(r"до\s+москв", tl):
            port = "Москва"
        elif re.search(r"до\s+казан", tl):
            port = "Казань"
        elif re.search(r"до\s+спб|до\s+питер|до\s+санкт-?петербург", tl):
            port = "СПб"
        else:
            port = "Города клиента"
    elif "владивосток" in tl:
        port = "Владивосток"
        includes_delivery = False
    elif "уссурийск" in tl:
        port = "Уссурийск"
        includes_delivery = False
    else:
        # "До РФ" / без указания города клиента означает до Уссурийска (доставка по РФ считается отдельно)
        port = "Уссурийск"
        includes_delivery = False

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

    is_new_text = bool(
        re.search(r"(?:без\s+пробега|\b0[\.\s]?000\s*км|\b0\s*км\b|абсолютно\s+нов|нов(?:ый|ая|ое)\s+авто(?:мобиль)?|состояние\s*[:\-—]?\s*нов)", tl)
    )
    if is_new_text:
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

    return {
        "id": msg["message_id"],
        "url": f"https://t.me/{CHANNEL}/{msg['message_id']}",
        "date": date_str,
        "post_rate": current_rate,
        "brand": brand,
        "model": model,
        "model_short": extract_short_model(brand, model),
        "year": year,
        "fuel_type": fuel_type,
        "engine": engine,
        "hp": hp,
        "mileage": mileage,
        "mileage_km": mileage_km,
        "condition": "new" if mileage_km == 0 else "used",
        "includes_delivery": includes_delivery,
        "delivery_days": "10–15 дней" if mileage_km == 0 else "30–35 дней",
        "drive": drive,
        "highlights": highlights,
        "price_rub": price_rub,
        "port": port,
        "status": "В наличии",
        "photo": photo_paths[0] if photo_paths else "",
        "photos": photo_paths,
    }


def main():
    current_rate = fetch_cbr_cny_rate()
    print("CBR CNY/RUB:", current_rate)

    cars_by_id = {}
    if os.path.exists(DATA_JSON):
        for c in json.load(open(DATA_JSON, "r", encoding="utf-8")):
            cars_by_id[c["id"]] = c

    offset = 0
    if os.path.exists(STATE_JSON):
        offset = json.load(open(STATE_JSON, "r", encoding="utf-8")).get("offset", 0)

    resp = requests.get(
        f"{API_BASE}/getUpdates",
        params={"offset": offset, "allowed_updates": json.dumps(["channel_post", "edited_channel_post"])},
        timeout=20,
    ).json()

    if not resp.get("ok"):
        raise RuntimeError(f"Telegram API error: {resp}")

    updates = resp.get("result", [])
    print(f"Fetched {len(updates)} updates from Bot API")

    # Group media_group_id posts
    albums = {}
    posts = []
    max_uid = offset
    for u in updates:
        max_uid = max(max_uid, u["update_id"] + 1)
        msg = u.get("channel_post") or u.get("edited_channel_post")
        if not msg:
            continue
        chat_user = (msg.get("chat", {}).get("username") or "").lower()
        if chat_user != CHANNEL.lower():
            continue
        posts.append(msg)
        mgid = msg.get("media_group_id")
        if mgid and msg.get("photo"):
            albums.setdefault(mgid, []).append(msg)

    for mgid in albums:
        albums[mgid].sort(key=lambda m: m["message_id"])

    for msg in posts:
        if msg.get("reply_to_message"):
            target_id = msg["reply_to_message"]["message_id"]
            txt = (msg.get("text") or msg.get("caption") or "").lower()
            if target_id in cars_by_id:
                if any(k in txt for k in ["продан", "выкуплен", "забронирован"]):
                    cars_by_id[target_id]["status"] = "Бронь / Выкуплен" if ("брон" in txt or "выкуп" in txt) else "Продан"
                if "цена снижена" in txt or "со скидкой" in txt:
                    pm = re.search(r"(\d[\d\.\s]{5,})\s*(?:₽|руб)", txt, re.I)
                    if pm:
                        val = int(re.sub(r"[^\d]", "", pm.group(1)))
                        if val > 400000:
                            cars_by_id[target_id]["price_rub"] = val
            continue

        mgid = msg.get("media_group_id")
        photo_msgs = albums.get(mgid, [msg] if msg.get("photo") else [])
        photo_paths = []
        for pm in photo_msgs:
            if pm.get("photo"):
                largest = pm["photo"][-1]["file_id"]
                p = download_bot_photo(largest, pm["message_id"])
                if p:
                    photo_paths.append(p)

        car = parse_post(msg, photo_paths, current_rate)
        if car:
            if car["id"] in cars_by_id and not car["photo"]:
                car["photo"] = cars_by_id[car["id"]].get("photo", "")
                car["photos"] = cars_by_id[car["id"]].get("photos", [])
            cars_by_id[car["id"]] = car

    cars = sorted(cars_by_id.values(), key=lambda x: x["id"], reverse=True)
    with open(DATA_JSON, "w", encoding="utf-8") as f:
        json.dump(cars, f, ensure_ascii=False, indent=2)
    with open(STATE_JSON, "w", encoding="utf-8") as f:
        json.dump({"offset": max_uid}, f)

    tpl = open(TEMPLATE_PATH, "r", encoding="utf-8").read()
    out = tpl.replace("__CARS_JSON__", json.dumps(cars, ensure_ascii=False, separators=(",", ":")))
    out = out.replace("__CURRENT_RATE__", f"{current_rate:.2f}")
    with open(OUTPUT_HTML, "w", encoding="utf-8") as f:
        f.write(out)

    print(f"Updated {len(cars)} cars -> {OUTPUT_HTML}")


if __name__ == "__main__":
    main()
