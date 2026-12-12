# АвтоСлед — Автообновляемый сайт-каталог

Этот проект автоматически каждые 2 дня забирает свежие посты и первые (внешние спереди) фотографии из канала `@avtosled21`, обновляет курс юаня по ЦБ РФ и пересобирает сайт на бесплатном хостинге **GitHub Pages**.

## Пошаговая настройка (займет ~10 минут)

### 1. Создайте репозиторий на GitHub
1. Зарегистрируйтесь или войдите на [github.com](https://github.com) и создайте новый репозиторий (например, `avtosled-catalog`).
2. Загрузите в него все файлы из этого архива (папки `.github/`, `docs/`, `scripts/`, `templates/`).
3. Перейдите в **Settings → Pages**: в разделе **Build and deployment** выберите `Deploy from a branch`, ветку `main` и папку `/docs`. После сохранения сайт сразу откроется по ссылке вида `https://ваш-логин.github.io/avtosled-catalog/`.

### 2. Получите ключи доступа к Telegram (один раз)
1. Откройте [my.telegram.org](https://my.telegram.org), войдите по номеру телефона и перейдите в **API development tools**.
2. Создайте приложение (название любое, например `AvtoSledCatalog`) и скопируйте **`api_id`** и **`api_hash`**.
3. На компьютере с Python установите библиотеку и получите строку сессии:
   ```bash
   pip install telethon
   python scripts/get_session.py
   ```
   Скрипт попросит ввести телефон и код из Telegram, после чего выведет длинную строку `TG_SESSION`.

### 3. Добавьте секреты в GitHub
1. В вашем репозитории откройте **Settings → Secrets and variables → Actions → New repository secret**.
2. Добавьте 3 секрета:
   - `TG_API_ID` — ваш `api_id`
   - `TG_API_HASH` — ваш `api_hash`
   - `TG_SESSION` — строка сессии из шага 2

### 4. Проверка
Откройте вкладку **Actions → Update AvtoSled Catalog → Run workflow**. Скрипт скачает фото, обновит курс ЦБ РФ и заново соберет `docs/index.html`. Дальше он будет запускаться сам каждые 2 дня в 09:00 МСК.
