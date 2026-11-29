# Project Zomboid Dedicated

> Warning: 100% human-debugged AI slop. Tested on real servers.

Ubuntu/Debian VPS · Windows 10/11

**ivent** — имя сервера во всех примерах. Замени на своё.

[Краткая инструкция](#краткая-инструкция) · [Подробное описание](#подробное-описание)

> Команды рассчитаны на main после merge. Для тестирования ветки замени refs/heads/main в URL на refs/heads/fix/server-permissions-and-launch и передай --tools-ref fix/server-permissions-and-launch деплою или --ref fix/server-permissions-and-launch установщику.

# Краткая инструкция

## 1. Деплой VPS

В поле **Post-install скрипт** при заказе:

```bash
#!/bin/sh
apt-get update && apt-get install -y curl
curl -fsSL https://raw.githubusercontent.com/Capt-Blackcat/pz_dedic_DMT/refs/heads/main/deploy_zomboid.sh -o "$HOME/deploy_zomboid.sh" && bash "$HOME/deploy_zomboid.sh"
```

Проверка результата и смена временных паролей:

```bash
sudo tail -n 60 /root/deploy.log
sudo passwd pidor1
sudo passwd pidor2
```

Команды pz-start, pz-import и pz-export устанавливаются автоматически и доступны обоим операторам.

### Уже установленный VPS: установка инструментов без деплоя

```bash
installer=$(mktemp) && curl -fsSL https://raw.githubusercontent.com/Capt-Blackcat/pz_dedic_DMT/refs/heads/main/install_pz_tools.sh -o "$installer" && sudo bash "$installer" && rm -f "$installer"
```

Дальнейшее обновление инструментов:

```bash
sudo pz-tools-update
```

Флаг --ref REF выбирает ветку, тег или коммит (по умолчанию main). Игра и сохранения не затрагиваются.

## 2. Экспорт мира с Windows

Останови локальный сервер. Выполни в PowerShell:

```powershell
Invoke-WebRequest -UseBasicParsing -Uri "https://raw.githubusercontent.com/Capt-Blackcat/pz_dedic_DMT/refs/heads/main/pz_export_local.ps1" -OutFile "$env:USERPROFILE\pz_export_local.ps1"
powershell -NoProfile -ExecutionPolicy Bypass -File "$env:USERPROFILE\pz_export_local.ps1" -Name ivent -Output "$env:USERPROFILE"
```

**Откуда:** %USERPROFILE%\Zomboid.  
**Куда:** ZIP в домашней папке Windows. Загрузи его через WinSCP в /home/zomboid/import/.

| Флаг | Назначение |
|---|---|
| -Name ivent | Имя сервера (обязательно) |
| -ConfigsOnly | Только конфиги |
| -DatabaseOnly | База аккаунтов и журналы SQLite |
| -WorldOnly | Вся папка мира |
| -PlayersOnly | Только папка ivent_player |
| -Source "D:\Zomboid" | Другой каталог данных |
| -Output "D:\Backups" | Каталог архива (по умолчанию текущий) |

Без флагов выбора компонентов — полный экспорт. Их можно комбинировать.

## 3. Импорт на VPS

В /home/zomboid/import/ должен быть **ровно один архив**. Имя архива произвольное.

```bash
sudo pz-import --name ivent
```

| Флаг | Назначение |
|---|---|
| --name ivent | Имя мира внутри архива (обязательно) |
| --verify-only | Проверка без остановки сервера и импорта |
| --require-full | Требовать полный комплект критических файлов |
| --require-manifest | Требовать манифест с исходными SHA-256 |
| --replace-saves | Полная замена предоставленных папок сохранений |

По умолчанию файлы объединяются. Для строгой проверки полного архива:

```bash
sudo pz-import --name ivent --require-full --require-manifest --verify-only
```

Убери --verify-only для импорта. Добавь --replace-saves, если старые файлы мира не нужны.

**Важно:** после успешного импорта входящий архив удаляется. Бэкапы сохраняются в /home/zomboid/backup/.

## 4. Экспорт с VPS

```bash
sudo pz-export --name ivent
```

Флаг: --name ivent. Результат: TAR.GZ в /home/zomboid/backup/.

## 5. Запуск сервера

<details>
<summary>Если используется Viewpoint: установка ZombieBuddy</summary>

```bash
sudo curl -fL https://github.com/zed-0xff/ZombieBuddy/releases/download/v2.3.4/ZombieBuddy.jar -o /home/zomboid/pzserver/ZombieBuddy.jar && sudo chown zomboid:zomboid /home/zomboid/pzserver/ZombieBuddy.jar && sudo chmod 644 /home/zomboid/pzserver/ZombieBuddy.jar && sudo python3 -c 'import json,pathlib,shutil,os; p=pathlib.Path("/home/zomboid/pzserver/ProjectZomboid64.json"); d=json.loads(p.read_text()); a=d["vmArgs"]; assert isinstance(a,list), "vmArgs must be a list"; agent="-javaagent:ZombieBuddy.jar"; a.append(agent) if agent not in a else None; b=p.with_name(p.name+".before-zombiebuddy"); shutil.copy2(p,b) if not b.exists() else None; t=p.with_name(p.name+".tmp-zombiebuddy"); t.write_text(json.dumps(d,ensure_ascii=False,indent=2)+"\n"); os.chmod(t,p.stat().st_mode); os.chown(t,p.stat().st_uid,p.stat().st_gid); os.replace(t,p)'
```

При необходимости установи Java-агент и на клиентах. После обновления SteamCMD проверь наличие -javaagent в конфигурации JVM.

</details>

```bash
sudo pz-start --name ivent
```

| Флаг | Назначение |
|---|---|
| --name ivent | Имя сервера (обязательно) |
| --port 16291 | Ручной выбор UDP-портов 16291/16292 |

Без --port используется сохранённая свободная пара, допустимые порты из INI или первая свободная пара 16271/16272, 16281/16282, 16291/16292 и далее. 16261/16262 зарезервированы для servertest. Остановленные миры сохраняют резерв; полностью удалённые миры освобождают порты автоматически.

### Консоль и логи

```bash
sudo -u zomboid screen -r ivent
sudo -u zomboid screen -ls
sudo tail -f /home/zomboid/Zomboid/ivent-startup.log
```

- Ctrl+A, затем D — отсоединиться от консоли.
- quit в игровой консоли — штатная остановка.
- SERVER STARTED — сервер готов.

### Тестовый сервер servertest

```bash
sudo systemctl start zomboid
sudo journalctl -u zomboid -f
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
│   ├── db/ivent.db                 # Аккаунты
│   ├── Saves/Multiplayer/
│   │   ├── ivent/                  # Мир
│   │   └── ivent_player/           # При наличии
│   ├── Logs/
│   └── ivent-startup.log
├── import/                         # Входящий архив
└── backup/                         # Экспорт и резервные копии
```

# Подробное описание

<details>
<summary>Деплой и права доступа</summary>

Деплой устанавливает зависимости, SteamCMD, игровой сервер, UFW, Fail2ban и создаёт каталоги. ACL назначаются до загрузки SteamCMD и повторно после установки. При прерывании установки деплой можно повторить на остановленном сервере.

pidor1 и pidor2 — доверенные администраторы с доступом на чтение и запись ко всему /home/zomboid. Процесс игры запускается от zomboid. Default ACL наследуются новыми файлами; режим 0600 или последующий chmod могут ограничить эффективные права.

Сервер автоматически не запускается. Служба zomboid предназначена только для servertest.

Установщик скачивает все Linux-скрипты из одного коммита, проверяет синтаксис и активирует новую версию только после успешной проверки. Код хранится отдельно от доступных операторам игровых файлов; домашние каталоги операторов не используются. При ошибке скачивания прежняя версия остаётся активной. Установленная ревизия: cat /opt/pz-tools/current/REVISION.

</details>

<details>
<summary>Экспорт и проверка целостности</summary>

Windows-экспортёр работает через PowerShell 5.1 без Python. Закрой игру и останови локальный сервер. Исходные данные не изменяются. Новые файлы внутри каталогов мира включаются автоматически; при изменении расположения самих каталогов потребуется обновление скрипта.

Оба экспортёра создают manifest.json с именем сервера, режимом full/partial, компонентами, путями, размерами и SHA-256. Готовый архив проверяется перед публикацией.

Критический комплект полного переноса:

- Server/ivent.ini и Server/ivent_SandboxVars.lua.
- db/ivent.db и журналы при наличии.
- Непустая Saves/Multiplayer/ivent/.
- ivent_player/ при наличии и с файлами.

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
sudo setfacl -R -P -m u:pidor1:rwX,u:pidor2:rwX,u:zomboid:rwX /home/zomboid && sudo find /home/zomboid -type d -exec setfacl -m d:u:pidor1:rwx,d:u:pidor2:rwx,d:u:zomboid:rwx {} +
```

Проверка:

```bash
sudo -u zomboid test -r /home/zomboid/Zomboid/Server/ivent_SandboxVars.lua && echo "SandboxVars READ OK"
sudo -u zomboid test -w /home/zomboid/Zomboid/db && echo "DB DIR WRITE OK"
getfacl /home/zomboid/Zomboid/Server/ivent_SandboxVars.lua
```

Лог деплоя в реальном времени:

```bash
sudo tail -f /root/deploy.log
```

Сохранение логов импорта и экспорта (Bash):

```bash
set -o pipefail
sudo pz-import --name ivent 2>&1 | tee "$HOME/pz-import-ivent.log"
sudo pz-export --name ivent 2>&1 | tee "$HOME/pz-export-ivent.log"
```

</details>

<details>
<summary>Проверки разработчика</summary>

```bash
python3 -m unittest discover -s tests -v
bash -n deploy_zomboid.sh
bash -n install_pz_tools.sh
python3 -m py_compile pz_import.py pz_validation.py pz_export.py pz_start.py
```

GitHub Actions проверяет Linux-скрипты и Windows-экспортёр. Реальный запуск, SteamCMD, Workshop, ACL и сеть проверяются отдельно на VPS.

</details>
