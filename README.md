# Проверка наказаний в Telegram

Скрипт читает чат со сводкой наказаний («Блокировка / Игрок / Модератор / Срок / Причина»), сверяет их с таблицей
правил и присылает вердикт, если наказание выдано некорректно. С Minecraft-модом не связан: правила просто
перенесены из него.

## Почему не обычный бот 
Бот в Telegram не видит сообщения других ботов (ни в группе, ни при отключённом privacy mode). Поэтому
скрипт читает чат от имени аккаунта через Telethon. Он только читает, ничего в чат не пишет.
Лучше использовать запасной аккаунт, а файл `session.session` никому не давать: это доступ к аккаунту.

## Установка
1. Установите Python 3.10+ и выполните `pip install -r requirements.txt`.
2. На https://my.telegram.org -> «API development tools» создайте приложение, возьмите `api_id` и `api_hash`.
3. (Необязательно) создайте бота через @BotFather (`/newbot`), добавьте его в чат, куда слать вердикты,
   узнайте id этого чата. Без бота вердикты приходят в «Избранное».
4. Скопируйте `.env.example` в `.env` и заполните `API_ID`, `API_HASH`, при желании `BOT_TOKEN` и `REPORT_CHAT_ID`.
5. Запустите `python watcher.py --list`. При первом запуске введите номер телефона и код из Telegram.
   Скрипт покажет id ваших чатов; id нужного впишите в `WATCH_CHATS`.
6. Запустите `python watcher.py`. Проверка: `python test_rules.py`.

## Правила
Таблица правил в конце `rules.py` (`rule("2.2.1", BAN, "12h/3d")`). Причина в сообщении должна содержать номер пункта,
срок должен входить в допустимые. Проверяются только баны и муты, кики и снятия пропускаются.
Модераторы из `IGNORED_MODERATORS` (по умолчанию Console, BbIJABNPOBATEJb, Ampermetorka, xan1keo, FYNYX, n3rty_, slavabeta; регистр не важен) и причины `test`/`тест` не проверяются.

## Хостинг без своего компьютера

### Вариант 1. Бесплатно: GitHub Actions (без карты, с задержкой)
Запуск по расписанию каждые 10 минут: скрипт забирает новые сообщения и проверяет их. Вердикт приходит с задержкой до ~10-15 минут.
1. На своём ПК: `python make_session.py` (спросит API_ID, API_HASH, телефон и код) и выведет строку сессии.
2. Создайте на github.com репозиторий и загрузите в него содержимое папки (кроме `.env` и `*.session`, они в `.gitignore`).
   Репозиторий лучше сделать **публичным**: у публичных репозиториев минуты Actions не ограничены, у приватных на бесплатном плане лимит 2000 мин/мес,
   а при запуске раз в 10 минут его не хватит. Секреты (токены, сессия) публичными не становятся.
3. Settings -> Secrets and variables -> Actions -> New repository secret. Добавьте: `API_ID`, `API_HASH`, `TG_SESSION` (строка из шага 1),
   `WATCH_CHATS`, а при желании `BOT_TOKEN` и `REPORT_CHAT_ID`.
4. Вкладка Actions -> «check-punishments» -> Run workflow, чтобы проверить. Первый запуск только запоминает последнее сообщение и ничего не проверяет.
Нюансы: GitHub может запускать расписание с опозданием или пропускать запуски; в репозитории без активности 60 дней расписание отключают
(включите заново во вкладке Actions или сделайте любой коммит). Строка `TG_SESSION` равна доступу к аккаунту, не публикуйте её.

### Вариант 2. Платный VPS (работает мгновенно, от ~150-400 ₽/мес)
Любой VPS с Ubuntu, который можно оплатить из России (Timeweb, Aéza, Beget, Selectel и т.п.). Файл `punish-checker.service` запускает
скрипт постоянно (`python watcher.py`).
1. Первый вход (код из Telegram): `python watcher.py --list` на своём ПК, появится `session.session`.
2. Загрузите папку на сервер: `scp -r punish-checker user@IP:~/`.
3. На сервере:
   ```
   sudo apt update && sudo apt install -y python3-pip python3-venv
   cd ~/punish-checker && python3 -m venv venv && ./venv/bin/pip install -r requirements.txt
   sudo cp punish-checker.service /etc/systemd/system/
   sudo systemctl enable --now punish-checker
   ```
   Логи: `journalctl -u punish-checker -f`. Пользователя и пути в `punish-checker.service` поправьте под свои (по умолчанию `ubuntu`).

### Вариант 3. Свой «сервер» дома

**Старый Android-телефон (Termux)**
1. Установите Termux и Termux:Boot из F-Droid (версия Termux из Google Play устарела и не обновляется).
2. В Termux: `pkg update && pkg install python unzip nano`, затем `termux-setup-storage` (разрешите доступ к файлам).
3. Закиньте `punish-checker.zip` в «Загрузки» телефона и выполните:
   ```
   cd ~ && unzip ~/storage/downloads/punish-checker.zip && cd punish-checker
   pip install -r requirements.txt
   cp .env.example .env && nano .env
   python watcher.py --list
   ```
   При первом запуске введите номер телефона и код из Telegram. Впишите нужный id в `WATCH_CHATS`, запустите `python watcher.py` и убедитесь, что работает.
4. Автозапуск: `mkdir -p ~/.termux/boot && cp termux/start-checker.sh ~/.termux/boot/ && chmod +x ~/.termux/boot/start-checker.sh`.
   Один раз откройте приложение Termux:Boot, чтобы оно зарегистрировалось. Логи: `tail -f ~/punish-checker/run.log`.
5. В настройках Android отключите оптимизацию батареи для Termux и Termux:Boot («Без ограничений»), разрешите автозапуск
   (на Xiaomi, Huawei, Samsung и т.п. есть свои «убийцы» фоновых приложений) и закрепите Termux в списке недавних.
6. Телефон держите на постоянной зарядке и Wi-Fi. Если аккумулятор вздулся или старый, лучше вынуть его (если телефон работает от сети)
   или ограничить заряд до 80%.

**Raspberry Pi (или любой старый ноутбук/мини-ПК с Linux)**
Подойдёт любая модель с Wi-Fi или Ethernet (Pi Zero 2 W, Pi 3/4 и т.д.). Поставьте Raspberry Pi OS Lite, включите SSH и
выполните шаги из «Варианта 2» (с 3-го пункта). В `punish-checker.service` замените `ubuntu` на своего пользователя (по умолчанию в Pi OS он задаётся при установке).
Проброс портов и белый IP не нужны: скрипт только сам подключается к Telegram.
