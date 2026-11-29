# Warning: 100% human-debugged AI slop. Tested on real servers.

# Project Zomboid Dedicated: deploy / import / export / start

Набор скриптов для Ubuntu/Debian VPS и Windows 10/11. Примеры используют имя сервера **ivent**; замени его на имя своего мира. Команды GitHub ниже используют main после merge рабочей ветки. Для тестирования до merge замени в URL refs/heads/main на refs/heads/fix/server-permissions-and-launch (включая оба файла импортёра).

## Быстрый запуск

### Деплой VPS в поле Post-install скрипт при заказе

```bash
#!/bin/sh
apt-get update && apt-get install -y curl
curl -fsSL https://raw.githubusercontent.com/Capt-Blackcat/pz_dedic_DMT/refs/heads/main/deploy_zomboid.sh -o "$HOME/deploy_zomboid.sh" && bash "$HOME/deploy_zomboid.sh"
```

Деплой выполняется от root. Сервер игры автоматически не запускается.

## 1. Проверка деплоя

```bash
sudo tail -n 60 /root/deploy.log
```

В конце должен быть блок ИТОГ, в разделе «Не удалось» — (нет). Для наблюдения за скачиванием SteamCMD:

```bash
sudo tail -f /root/deploy.log
```

Вывод записывается в лог, поэтому тишина в первой SSH-сессии не означает зависание. Если VPS перезагрузился во время установки, повторно скачай и запусти деплой. SteamCMD повторно проверит установленные файлы. Не выполняй повторный деплой поверх работающего игрового сервера.

После первого деплоя обязательно смени временные пароли обоих операторов:

```bash
sudo passwd pidor1
sudo passwd pidor2
```

## 2. Экспорт локального мира (Windows 10/11)

Закрой Project Zomboid и останови локальный сервер. Открой PowerShell от своего обычного пользователя. Python не нужен: используется Windows PowerShell 5.1.

```powershell
Invoke-WebRequest -UseBasicParsing -Uri "https://raw.githubusercontent.com/Capt-Blackcat/pz_dedic_DMT/refs/heads/main/pz_export_local.ps1" -OutFile "$env:USERPROFILE\pz_export_local.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\pz_export_local.ps1" -Name ivent -Output "$env:USERPROFILE"
```

Готовый ZIP появится в домашней папке Windows, например ivent_2026-11-29_14-30-00.zip. Исходные сохранения не удаляются и не перемещаются. Скрипт автоматически собирает конфиги, базу, весь каталог мира и _player при наличии. Новые файлы внутри этих каталогов включаются без изменения скрипта; изменение расположения каталогов в самой игре может потребовать обновления инструмента.

Скрипт записывает пути, размеры и SHA-256 каждого файла в manifest.json и повторно проверяет готовый ZIP перед публикацией. Для полного экспорта обязательны непустые ivent.ini, ivent_SandboxVars.lua, ivent.db и непустая папка мира. Опциональная папка _player включается, если существует и содержит файлы.

| Параметр | Назначение |
| --- | --- |
| -Name ivent | Обязательное имя сервера |
| -Source "D:\Zomboid" | Нестандартный каталог данных; по умолчанию %USERPROFILE%\Zomboid |
| -Output "D:\Backups" | Каталог для готового ZIP; по умолчанию текущий каталог |
| -ConfigsOnly | Только настройки |
| -DatabaseOnly | Только основная база аккаунтов и её sidecar-файлы |
| -WorldOnly | Вся папка мира, включая находящиеся в ней базы |
| -PlayersOnly | Только отдельная папка ivent_player |

Без флагов выбора компонентов экспорт полный. Флаги выбора можно комбинировать, например:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\pz_export_local.ps1" -Name ivent -ConfigsOnly -DatabaseOnly -Output "$env:USERPROFILE"
```

Загрузи готовый ZIP через WinSCP в /home/zomboid/import/ на VPS. Не перепаковывай его вручную и не редактируй manifest.json.

## 3. Импорт / восстановление мира на VPS

В /home/zomboid/import/ должен находиться ровно один поддерживаемый архив. Имя архива произвольное. --name указывает на имя мира **внутри** архива.

Первый запуск или обновление импортёра (оба файла обязательны, скачиваются в личный домашний каталог оператора, чтобы не конфликтовать с другим оператором в /tmp):

```bash
curl -fsSL https://raw.githubusercontent.com/Capt-Blackcat/pz_dedic_DMT/refs/heads/main/pz_validation.py -o "$HOME/pz_validation.py" && curl -fsSL https://raw.githubusercontent.com/Capt-Blackcat/pz_dedic_DMT/refs/heads/main/pz_import.py -o "$HOME/pz_import.py" && sudo python3 "$HOME/pz_import.py" --name ivent
```

Последующие импорты:

```bash
sudo python3 "$HOME/pz_import.py" --name ivent
```

| Флаг | Назначение |
| --- | --- |
| --name ivent | Обязательное имя мира |
| --verify-only | Только проверка архива; не останавливает сервер, не устанавливает файлы, не удаляет архив |
| --require-full | Требовать комплект критических компонентов полного мира |
| --require-manifest | Требовать manifest.json и совпадение исходных SHA-256 |
| --replace-saves | Полностью заменить только предоставленные папки мира/игроков вместо объединения |

Для нового полного архива с Windows или Linux рекомендуется сначала проверка:

```bash
sudo python3 "$HOME/pz_import.py" --name ivent --require-full --require-manifest --verify-only
```

Затем импорт:

```bash
sudo python3 "$HOME/pz_import.py" --name ivent --require-full --require-manifest
```

Если нужен именно полный перенос без оставшихся старых файлов в предоставленных папках сохранений:

```bash
sudo python3 "$HOME/pz_import.py" --name ivent --require-full --require-manifest --replace-saves
```

**По умолчанию импорт объединяет содержимое:** одноимённые файлы заменяются, отсутствующие в архиве сохраняются. --replace-saves не удаляет другие миры и не удаляет компоненты, которых нет в архиве.

Импортёр автоматически проверяет манифест, если он присутствует, даже без дополнительных флагов. Архив с режимом full должен содержать критический комплект. Partial допускает выбранные компоненты. Для старых архивов без манифеста выводится предупреждение: сравнение с исходной локальной копией невозможно, но распакованные и установленные файлы всё равно сверяются. Проверяется SQLite (quick_check на временной копии); повреждённые базы отклоняются.

При полном импорте проверяются .ini, _SandboxVars.lua, основная база и непустой мир. Это проверка структуры и байтов, а не гарантия совместимости версии игры, всех модов и содержимого игровых чанков.

Перед изменениями проверяются архив и назначение файлов. Если выбранный сервер работает, скрипт запрашивает разрешение остановить его. Создаётся резервная копия затронутых компонентов, затем выполняется импорт, выставляются владельцы и ACL, проверяются итоговые SHA-256. При ошибке установки или сверки предпринимается откат. Архив удаляется только после успешного импорта. Не удаляй исходную копию до проверки запуска.

Старые ручные архивы поддерживаются: Server/, db/, Saves/Multiplayer/, Multiplayer/, общая внешняя папка и отдельные папки мира/игроков. Регистр структурных каталогов не важен (server/ и Server/ равнозначны). Имена самих миров и файлов должны соответствовать --name. Неоднозначные каталоги отклоняются. Не распознанные файлы выводятся в предупреждении; --require-full отклоняет старый архив с лишними нераспознанными файлами. ZIP/TAR поддерживаются встроенными средствами, RAR/7Z требуют внешних утилит.

Чтобы сохранить вывод импорта в файл с корректным кодом ошибки (Bash):

```bash
set -o pipefail
sudo python3 "$HOME/pz_import.py" --name ivent 2>&1 | tee "$HOME/pz-import-ivent.log"
```

## 4. Экспорт мира с VPS в бэкап

```bash
curl -fsSL https://raw.githubusercontent.com/Capt-Blackcat/pz_dedic_DMT/refs/heads/main/pz_export.py -o "$HOME/pz_export.py" && sudo python3 "$HOME/pz_export.py" --name ivent
```

Последующие запуски:

```bash
sudo python3 "$HOME/pz_export.py" --name ivent
```

Единственный обязательный флаг — --name. Скрипт остановит целевой сервер после подтверждения, проверит SQLite и соберёт полный TAR.GZ в /home/zomboid/backup/. Архив содержит manifest.json с SHA-256; содержимое готового архива проверяется до публикации. Другие бэкапы не заменяются. После операции сервер остаётся остановленным.

Лог экспорта:

```bash
set -o pipefail
sudo python3 "$HOME/pz_export.py" --name ivent 2>&1 | tee "$HOME/pz-export-ivent.log"
```

## Запуск

### При наличии Viewpoint перед первым запуском выполнить:
```bash
sudo curl -fL https://github.com/zed-0xff/ZombieBuddy/releases/download/v2.3.4/ZombieBuddy.jar -o /home/zomboid/pzserver/ZombieBuddy.jar && sudo chown zomboid:zomboid /home/zomboid/pzserver/ZombieBuddy.jar && sudo chmod 644 /home/zomboid/pzserver/ZombieBuddy.jar && sudo python3 -c 'import json,pathlib,shutil,os; p=pathlib.Path("/home/zomboid/pzserver/ProjectZomboid64.json"); d=json.loads(p.read_text()); a=d["vmArgs"]; assert isinstance(a,list), "vmArgs must be a list"; agent="-javaagent:ZombieBuddy.jar"; a.append(agent) if agent not in a else None; b=p.with_name(p.name+".before-zombiebuddy"); shutil.copy2(p,b) if not b.exists() else None; t=p.with_name(p.name+".tmp-zombiebuddy"); t.write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n"); os.chmod(t,p.stat().st_mode); os.chown(t,p.stat().st_uid,p.stat().st_gid); os.replace(t,p)'
```

Агент на Linux не заменяет установку и активацию ZombieBuddy на клиентах, если мод требует клиентский Java-агент. WorkshopItems и Mods должны быть корректно указаны в INI. SteamCMD validate при повторном деплое может восстановить штатную конфигурацию JVM; после обновления проверь наличие -javaagent.

### Первичный запуск сервера PZ (деплой или свежий импорт)

```bash
curl -fsSL https://raw.githubusercontent.com/Capt-Blackcat/pz_dedic_DMT/refs/heads/main/pz_start.py -o "$HOME/pz_start.py" && sudo python3 "$HOME/pz_start.py" --name ivent
```

### Последующие запуски

```bash
sudo python3 "$HOME/pz_start.py" --name ivent
```

| Флаг | Назначение |
| --- | --- |
| --name ivent | Имя сервера |
| --port 16291 | Явный основной UDP-порт; второй порт 16292 |

```bash
sudo python3 "$HOME/pz_start.py" --name ivent --port 16291
```

Без --port выбираются свободные порты или ранее сохранённое назначение. Скрипт проверяет конфликтующие порты, обновляет INI и реестр /etc/zomboid/ports/, открывает UFW, проверяет доступ zomboid и создаёт Screen-сессию. Внешний firewall провайдера нужно настроить отдельно.

### Консоль, лог и остановка

```bash
sudo -u zomboid screen -r ivent
sudo -u zomboid screen -ls
sudo tail -f /home/zomboid/Zomboid/ivent-startup.log
```

Для отсоединения от консоли нажми Ctrl+A, затем D. Для штатной остановки введи quit в игровой консоли. Не используй kill -9 при обычной остановке. Наличие Screen не означает готовность игрового сервера: дождись SERVER STARTED. Лог остаётся на диске после завершения процесса.

### Пустой тестовый сервер servertest

```bash
sudo systemctl start zomboid
sudo journalctl -u zomboid -f
```

Остановка: sudo systemctl stop zomboid. Это отдельный сервис, не ivent; pz_start.py намеренно не запускает servertest. Автозапуск службы отключён.

## Права доступа и восстановление после ручной загрузки

Оба оператора имеют доступ на чтение и запись ко всему /home/zomboid, вход в каталоги и запуск исполняемых файлов. Сервер работает от zomboid. Default ACL наследуются новыми объектами, однако ограничивающий режим создания файла (например 0600) или последующий chmod может урезать эффективные права. Если файлы переносились вручную, останови сервер и восстанови права:

```bash
sudo setfacl -R -P -m u:pidor1:rwX,u:pidor2:rwX,u:zomboid:rwX /home/zomboid && sudo find /home/zomboid -type d -exec setfacl -m d:u:pidor1:rwx,d:u:pidor2:rwx,d:u:zomboid:rwx {} +
```

Проверка доступа от имени игрового процесса:

```bash
sudo -u zomboid test -r /home/zomboid/Zomboid/Server/ivent_SandboxVars.lua && echo "SandboxVars READ OK"
sudo -u zomboid test -w /home/zomboid/Zomboid/db && echo "DB DIR WRITE OK"
getfacl /home/zomboid/Zomboid/Server/ivent_SandboxVars.lua
```

Операторы являются доверенными администраторами VPS. Не выдавай такие права посторонним пользователям: запись в исполняемые файлы и конфиги позволяет менять поведение сервера.

## Где что лежит

```text
/home/zomboid/
├── steamcmd/
├── pzserver/
│   └── steamapps/workshop/content/108600/
├── Zomboid/
│   ├── Server/
│   │   ├── ivent.ini
│   │   └── ivent_SandboxVars.lua
│   ├── db/ivent.db
│   ├── Saves/Multiplayer/
│   │   ├── ivent/
│   │   └── ivent_player/ (при наличии)
│   ├── Logs/
│   └── ivent-startup.log
├── import/
└── backup/
```

## Проверки разработчика

```bash
python3 -m unittest discover -s tests -v
bash -n deploy_zomboid.sh
python3 -m py_compile pz_import.py pz_validation.py pz_export.py pz_start.py
```

Автоматические тесты работают во временных каталогах и не требуют реального игрового сервера. Проверки WinSCP, SteamCMD, Workshop, ACL и сетевого доступа на реальном VPS выполняются отдельно.
