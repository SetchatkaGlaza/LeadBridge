# Публикация на GitHub

Репозиторий: **github.com/SetchatkaGlaza/leadbridge**. Если его ещё нет, создайте пустой: github.com → **New repository** → имя `leadbridge`, **Public**, без README, .gitignore и лицензии (они уже есть в проекте) → **Create repository**.

## 1. Залить код (Git Bash)

1. Распакуйте архив `D1_LeadBridge.zip`, например в `C:\Projects`. Получится папка `C:\Projects\leadbridge`.
2. Откройте папку `leadbridge`, кликните правой кнопкой по пустому месту → **Open Git Bash here**.
3. Вставьте команды по одной (вставка в Git Bash: `Shift + Insert`):

```bash
git init
git add .
git update-index --chmod=+x scripts/run.sh scripts/test.sh
git commit -m "LeadBridge: заявки с Авито в Битрикс24 и Telegram"
git branch -M main
git remote add origin https://github.com/SetchatkaGlaza/leadbridge.git
git push -u origin main
```

Строка с `--chmod=+x` нужна, чтобы на Linux и macOS скрипты запускались без лишних команд.

Если Git попросит войти, откроется окно браузера: нажмите **Sign in with your browser** и подтвердите.

Проверка: откройте страницу репозитория. Должен показаться README с картинками и схемой. Через 2-3 минуты во вкладке **Actions** появится зелёная галочка: это прошли автотесты.

Дальнейшие правки заливаются тремя командами:

```bash
git add .
git commit -m "что поменяли"
git push
```

## 2. Оформить страницу репозитория

**Описание и темы.** На странице репозитория справа, у блока **About**, нажмите шестерёнку и заполните:

- **Description:**
  ```text
  Заявки с Авито в Битрикс24 и Telegram: вебхук Messenger API, автоответ по шаблонам без нейросети, разбор типа обращения и телефона, лид в CRM с перепиской, карточка менеджеру с кнопками и ответом через Reply. Эмуляторы Авито и Битрикс24 для демо. FastAPI + React.
  ```
- **Topics** (вводите по одной, после каждой Enter):
  ```text
  avito bitrix24 telegram-bot crm lead-generation webhook integration autoresponder fastapi react typescript sqlalchemy docker python
  ```
- Галочки **Releases**, **Packages** и **Deployments** можно снять.
- **Save changes**.

**Картинка для ссылок.** Когда ссылку на репозиторий отправляют в Telegram или ВК, показывается превью. Чтобы там была красивая картинка:
**Settings** (вкладка вверху репозитория) → блок **Social preview** → **Edit** → **Upload an image** → выберите `docs/github/social-preview.jpg`.

**Закрепить в профиле.** Откройте свой профиль github.com/SetchatkaGlaza → **Customize your pins** → отметьте `leadbridge` → **Save pins**.

## 3. Что не попадёт в репозиторий

Файл `.gitignore` уже настроен: не заливаются `.env` (там пароль админки, вебхук Битрикс24, токен бота и ключи Авито), `.venv`, `node_modules`, база в `backend/data/`, архивы `*.zip` и рабочая папка `_gen`. В репозиторий кладётся только образец `.env.example`.

Перед первым `git push` проверьте командой `git status`, что в списке нет `.env`. Адрес вебхука Битрикс24 и токен бота дают полный доступ к CRM и боту: если они случайно попали на GitHub, удалите вебхук на портале и выпустите новый токен в @BotFather (`/revoke`).

Собранный фронтенд `backend/app/web` в репозиторий **попадает** специально: так проект запускается из скачанного ZIP без Node.js.

## 4. Автотесты на GitHub (CI)

Файл `.github/workflows/ci.yml` запускается сам при каждом `git push`:

- тесты бэкенда на SQLite и на PostgreSQL 17;
- тесты фронтенда, проверка типов и сборка на Node 22.

Ключи для CI не нужны: Авито, Битрикс24 и Telegram в тестах подменяются.

Значок статуса уже стоит в README под заголовком.

## 5. Если захотите живое демо

Проекту нужен Python-сервер, поэтому GitHub Pages не подойдёт. Подойдёт любой VPS или хостинг с Docker: `docker compose up -d --build`, затем в `.env` укажите `PUBLIC_URL=https://ваш-домен` и смените `ADMIN_PASSWORD`, а HTTPS поставьте через nginx или Caddy.

Для публичного демо оставьте режим эмулятора и `DEMO_RESET=true`, а токен бота не указывайте: иначе посетители демо будут слать уведомления в ваш Telegram. У клиента ставьте `SEED_DEMO=false` и `DEMO_RESET=false`.
