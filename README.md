# Project Zomboid Dedicated

> Warning: 100% human-debugged AI slop. Tested on real servers.

Ubuntu/Debian VPS · Windows 10/11

**event** — имя сервера во всех примерах. Замени на своё.

[Краткая инструкция](#краткая-инструкция) · [Подробное описание](#подробное-описание)

# Краткая инструкция

## Деплой VPS

В поле **Post-install скрипт** при заказе:

```bash
#!/bin/sh
apt-get update && apt-get install -y curl
curl -fsSL https://raw.githubusercontent.com/Capt-Blackcat/pz_dedic_DMT/refs/heads/main/deploy_zomboid.sh -o "$HOME/deploy_zomboid.sh" && bash "$HOME/deploy_zomboid.sh"
```

### Проверить результат деплоя

```bash
sudo tail -n 60 /root/deploy.log
```

### Сменить временный пароль оператора

Замени `user` на имя пользователя.

```bash
sudo passwd user
```

Команды `pz-start`, `pz-import`, `pz-export` и `pz-permissions` устанавливаются автоматически. Доступ к игровым файлам предоставляется членам группы `sudo`.

### Уже установленный VPS: установка инструментов без деплоя

```bash
installer=$(mktemp) && curl -fsSL https://raw.githubusercontent.com/Capt-Blackcat/pz_dedic_DMT/refs/heads/main/install_pz_tools.sh -o "$installer" && sudo bash "$installer" && rm -f "$installer"
```

Дальнейшее обновление инструментов:

```bash
sudo pz-tools-update
```

Флаг `--ref REF` выбирает ветку, тег или коммит (по умолчанию main). Игра и сохранения не затрагиваются.

**При переходе со старой версии без `pz-permissions`:** один раз используй команду установки инструментов без деплоя выше. Старый установщик ещё не знает о новом файле и новой команде; обычный `pz-tools-update` нужно было бы выполнить дважды.

### Восстановить права существующих файлов

После обновления со старой версии, ручной загрузки или при проблемах с доступом:

```bash
sudo pz-permissions
```

Не выполняй одновременно с импортом, экспортом или обновлением SteamCMD. Команда меняет только ACL игровых каталогов, не перезапускает серверы.

### Добавить нового оператора

Для уже созданной учётной записи (замени `user` на имя):

```bash
sudo usermod -aG sudo user
```

Это предоставляет полные административные права. После добавления пользователь должен полностью переподключиться по SSH/SFTP. ACL группы наследуются всеми её участниками; отдельные записи для каждого оператора не нужны.

### WinSCP: файл загружен, но Permission denied при установке прав или timestamp

В настройках передачи отключи `Set permissions` и `Preserve timestamp`. Даже с ACL на запись менять режим и произвольное время чужого файла может только владелец или привилегированный процесс. Это не ошибка записи содержимого.

## 1. Экспорт мира с Windows

Закрой игру и останови локальный сервер.

### Скачать скрипт (PowerShell)

```powershell
Invoke-WebRequest -UseBasicParsing -Uri "https://raw.githubusercontent.com/Capt-Blackcat/pz_dedic_DMT/refs/heads/main/pz_export_local.ps1" -OutFile "$env:USERPROFILE\pz_export_local.ps1"
```

### Экспортировать мир (PowerShell)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\pz_export_local.ps1" -Name event -Output "$env:USERPROFILE"
```

**Откуда:** %USERPROFILE%\Zomboid.  
**Куда:** ZIP в домашней папке Windows. Загрузи его через WinSCP в /home/zomboid/import/.

| Флаг | Назначение |
|---|---|
| -Name event | Имя сервера (обязательно) |
| -ConfigsOnly | Только конфиги |
| -DatabaseOnly | База аккаунтов и журналы SQLite |
| -WorldOnly | Вся папка мира |
| -PlayersOnly | Только папка event_player |
| -Source "D:\Zomboid" | Другой каталог данных |
| -Output "D:\Backups" | Каталог архива (по умолчанию текущий) |

Без флагов выбора компонентов — полный экспорт. Их можно комбинировать.

## 2. Импорт на VPS

В /home/zomboid/import/ должен быть **ровно один архив**. Имя архива произвольное.

```bash
sudo pz-import --name event
```

| Флаг | Назначение |
|---|---|
| --name event | Имя мира внутри архива (обязательно) |
| --verify-only | Проверка без остановки сервера и импорта |
| --require-full | Требовать полный комплект критических файлов |
| --require-manifest | Требовать манифест с исходными SHA-256 |
| --replace-saves | Полная замена предоставленных папок сохранений |

По умолчанию файлы объединяются.

### Проверить полный архив без импорта

```bash
sudo pz-import --name event --require-full --require-manifest --verify-only
```

### Импортировать полный архив с проверкой манифеста

```bash
sudo pz-import --name event --require-full --require-manifest
```

### Импортировать с полной заменой предоставленных папок сохранений

```bash
sudo pz-import --name event --require-full --require-manifest --replace-saves
```

**Важно:** после успешного импорта входящий архив удаляется. Бэкапы сохраняются в /home/zomboid/backup/.

## 3. Экспорт с VPS

```bash
sudo pz-export --name event
```

Флаг: --name event. Результат: TAR.GZ в /home/zomboid/backup/.

## 4. Запуск сервера

<details>
<summary>Если используется Viewpoint: установка ZombieBuddy</summary>

```bash
sudo curl -fL https://github.com/zed-0xff/ZombieBuddy/releases/download/v2.3.4/ZombieBuddy.jar -o /home/zomboid/pzserver/ZombieBuddy.jar && sudo chown zomboid:zomboid /home/zomboid/pzserver/ZombieBuddy.jar && sudo chmod 644 /home/zomboid/pzserver/ZombieBuddy.jar && sudo python3 -c 'import json,pathlib,shutil,os; p=pathlib.Path("/home/zomboid/pzserver/ProjectZomboid64.json"); d=json.loads(p.read_text()); a=d["vmArgs"]; assert isinstance(a,list), "vmArgs must be a list"; agent="-javaagent:ZombieBuddy.jar"; a.append(agent) if agent not in a else None; b=p.with_name(p.name+".before-zombiebuddy"); shutil.copy2(p,b) if not b.exists() else None; t=p.with_name(p.name+".tmp-zombiebuddy"); t.write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n"); os.chmod(t,p.stat().st_mode); os.chown(t,p.stat().st_uid,p.stat().st_gid); os.replace(t,p)'
```

При необходимости установи Java-агент и на клиентах. После обновления SteamCMD проверь наличие -javaagent в конфигурации JVM.

</details>

### Запустить сервер в фоне

```bash
sudo pz-start --name event
```

| Флаг | Назначение |
|---|---|
| --name event | Имя сервера (обязательно) |
| --port 16291 | Ручной выбор UDP-портов 16291/16292 |

Без --port используется сохранённая свободная пара, допустимые порты из INI или первая свободная пара 16271/16272, 16281/16282, 16291/16292 и далее. 16261/16262 зарезервированы для servertest. Остановленные миры сохраняют резерв; полностью удалённые миры освобождают порты автоматически.

### Подключиться к действующей консоли

```bash
sudo -u zomboid screen -r event
```

Дождись сообщения `SERVER STARTED`: сервер готов к подключению игроков.

### Увести сервер в фон (без остановки)

Внутри Screen нажми:

```text
Ctrl + A, затем D
```

После этого можно закрыть SSH-сессию.

### Посмотреть список активных Screen-сессий

```bash
sudo -u zomboid screen -ls
```

### Подключиться к уже занятой консоли

```bash
sudo -u zomboid screen -d -r event
```

Отсоединяет предыдущий терминал, не останавливая сервер.

### Посмотреть лог запуска

```bash
sudo tail -f /home/zomboid/Zomboid/event-startup.log
```

Ctrl+C — выйти из просмотра лога, не останавливая сервер.

### Остановить сервер

Подключись к действующей игровой консоли и введи:

```text
quit
```

## 5. Тестовый сервер servertest

### Запустить

```bash
sudo systemctl start zomboid
```

### Посмотреть логи

```bash
sudo journalctl -u zomboid -f
```

### Остановить

```bash
sudo systemctl stop zomboid
```

## Где что лежит

```text
/opt/pz-tools/current/              # Общая версия скриптов (root:root)
/usr/local/bin/pz-*                 # Команды операторов

/home/zomboid/
├── steamcmd/
├── pzserver/                       # Серверные файлы
│   └── steamapps/workshop/content/108600/
├── Zomboid/
│   ├── Server/                     # INI, Lua
│   ├── db/event.db                 # Аккаунты
│   ├── Saves/Multiplayer/
│   │   ├── event/                  # Мир
│   │   └── event_player/           # При наличии
│   ├── Logs/
│   └── event-startup.log
├── import/                         # Входящий архив
└── backup/                         # Экспорт и резервные копии
```

# Подробное описание

<details>
<summary>Деплой и права доступа</summary>

Деплой устанавливает зависимости, SteamCMD, игровой сервер, UFW, Fail2ban и создаёт каталоги. ACL назначаются до загрузки SteamCMD и повторно после установки. При прерывании установки деплой можно повторить на остановленном сервере.

Операторы — участники системной группы `sudo` (Ubuntu/Debian). ACL группы действуют для текущих и будущих членов после повторного входа. Игровые данные доступны `zomboid`; его не добавляем в sudo. `pz-permissions` восстанавливает ACL в `Zomboid`, `pzserver`, `steamcmd`, `import`, `backup` и доступ к их родительскому каталогу, пропуская ссылки и временные файлы импорта/экспорта. `/etc/zomboid` и `/opt/pz-tools` не затрагиваются. Default ACL наследуются новыми файлами; явный режим 0600 или последующий chmod могут ограничить эффективные права. В таком случае повтори `sudo pz-permissions`. Учетные записи с индивидуальными sudoers-правилами, но без членства в группе `sudo`, не получают этот ACL автоматически.

Сервер автоматически не запускается. Служба zomboid предназначена только для servertest.

Установщик скачивает все Linux-скрипты из одного коммита, проверяет синтаксис и активирует новую версию только после успешной проверки. Код хранится отдельно от доступных операторам игровых файлов; домашние каталоги операторов не используются. При ошибке скачивания прежняя версия остаётся активной. Установленная ревизия: cat /opt/pz-tools/current/REVISION.

</details>

<details>
<summary>Экспорт и проверка целостности</summary>

Windows-экспортёр работает через PowerShell 5.1 без Python. Закрой игру и останови локальный сервер. Исходные данные не изменяются. Новые файлы внутри каталогов мира включаются автоматически; при изменении расположения самих каталогов потребуется обновление скрипта.

Оба экспортёра создают manifest.json с именем сервера, режимом full/partial, компонентами, путями, размерами и SHA-256. Готовый архив проверяется перед публикацией.

Критический комплект полного переноса:

- Server/event.ini и Server/event_SandboxVars.lua.
- db/event.db и журналы при наличии.
- Непустая Saves/Multiplayer/event/.
- event_player/ при наличии и с файлами.

Linux-экспортёр проверяет SQLite на временных копиях. Не перепаковывай архивы и не изменяй manifest.json.

</details>

<details>
<summary>Импорт, совместимость и откат</summary>

Импортёр проверяет структуру, соответствие имени, манифест при наличии, SHA-256 и SQLite (quick_check). После копирования сверяются хэши установленных файлов и настраивается доступ zomboid.

Старые архивы без манифеста тоже принимаются: сверяются распакованные и установленные файлы, но исходные контрольные суммы неизвестны. Поддерживаются ZIP, TAR и RAR/7Z (с внешними утилитами). Допустимы отдельные Server/, db/, Multiplayer/, папки мира/игроков и общая внешняя папка. Регистр служебных каталогов не важен. Нераспознанные файлы выводятся в предупреждении; --require-full отклоняет неполный старый архив или архив с нераспознанными файлами.

По умолчанию импорт сохраняет файлы, которых нет в архиве. --replace-saves заменяет только предоставленные папки мира/игроков. Другие миры не удаляются. Перед изменением создаётся бэкап затронутых компонентов; при ошибке выполняется попытка отката.

Импорт и Linux-экспорт запрашивают подтверждение остановки работающего целевого сервера. После операции запуск вручную. Проверка целостности не гарантирует совместимость версии игры и модов.

</details>

<details>
<summary>Порты, диагностика и восстановление ACL</summary>

Реестр портов: /etc/zomboid/ports/. Скрипт проверяет конфликты, обновляет INI, открывает UDP в UFW и восстанавливает права выбранного мира. Firewall провайдера настраивается отдельно.

После ручной загрузки или распаковки при остановленном сервере:

```bash
sudo pz-permissions
```

**Проверка чтения SandboxVars:**

```bash
sudo -u zomboid test -r /home/zomboid/Zomboid/Server/event_SandboxVars.lua && echo "SandboxVars READ OK"
```

**Проверка записи в каталог базы:**

```bash
sudo -u zomboid test -w /home/zomboid/Zomboid/db && echo "DB DIR WRITE OK"
```

**Просмотр ACL:**

```bash
getfacl /home/zomboid/Zomboid/Server/event_SandboxVars.lua
```

Лог деплоя в реальном времени:

```bash
sudo tail -f /root/deploy.log
```

**Импорт с сохранением лога (Bash):**

```bash
(set -o pipefail; sudo pz-import --name event 2>&1 | tee "$HOME/pz-import-event.log")
```

**Экспорт с сохранением лога (Bash):**

```bash
(set -o pipefail; sudo pz-export --name event 2>&1 | tee "$HOME/pz-export-event.log")
```

</details>

<details>
<summary>Проверки разработчика</summary>

**Регрессионные тесты:**

```bash
python3 -m unittest discover -s tests -v
```

**Синтаксис деплоя:**

```bash
bash -n deploy_zomboid.sh
```

**Синтаксис установщика:**

```bash
bash -n install_pz_tools.sh
```

**Компиляция Python:**

```bash
python3 -m py_compile pz_import.py pz_validation.py pz_export.py pz_start.py pz_permissions.py
```

GitHub Actions проверяет Linux-скрипты и Windows-экспортёр. Реальный запуск, SteamCMD, Workshop, ACL и сеть проверяются отдельно на VPS.

</details>
