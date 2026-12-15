# GigaAM Speech

Кроссплатформенная утилита STT для преобразования речи в текст при помощи модели GigaAM.
Зажимаете ctrl+shift+space — говорите — отпускаете: текст вставляется в любое приложение на место курсора, так же возможность начать/остановить диктовку по голосовой команде. (По умолчанию фраза для начала диктовки: "Гига, начинаем запись", "Гига, начинаем диктовку". Для остановки записи: "Гига стоп" )
Распознавание локальное, ничего не уходит в сеть, полностью открытый исходный код. 

## Возможности

- Поддерживаемые языки: русский, английский, немецкий, испанский, французский, датский, итальянский, польский, португальский, румынский, азербайджанский, башкирский, беларусский, армянский, грузинский, киргизский, казахский, таджикский, туркменский, татарский, узбекский
- Две модели на выбор: `v4_rnnt` — русский, английский, `multilingual_v2_rnnt` — мультиязычная. 
- потоковое распознавание GigaAM v4 (стриминг 160/320/640 мс)
- фоновый режим без окна и автозапуск при входе в cистему. 
- уточнение фразы полноконтекстной моделью перед вставкой
- preroll/tail, чтобы не обрезались первый и последний слоги
- Автоматически подхватывает микрофон, подключённый после запуска скрипта, и переоткрывает поток при смене устройства по умолчанию.
- Есть опция диктовать при помощи push-to-talk, то есть, зажатия клавиши, либо по голосовой команде. 

## Установка

### Требования

- **ОС:** Windows 10/11, Linux (X11) или macOS
- **Python:** 3.10 или новее, оптимально Python 3.12 - https://www.python.org/downloads/
- **ffmpeg** в `PATH` (нужен для распознавания)
- GigaAM -ставить не нужно, есть в requirements.txt https://github.com/salute-developers/GigaAM/blob/main/README_ru.md
- **~2 ГБ ОЗУ** для моделей (больше — если включать уточнение)
- **Опционально:** видеокарта NVIDIA с CUDA — для ускорения, в отсутствие видеокарты обработкой речи занимается CPU


### Шаг 1. Системные зависимости

#### Windows

**ffmpeg**. Скачайте готовый бинарник (например, [gyan.dev/ffmpeg/builds](https://www.gyan.dev/ffmpeg/builds/)) и добавьте папку `bin` в переменную окружения `PATH`.

Проверьте в новом окне терминала:
```powershell
ffmpeg -version
```

#### Linux
```bash
sudo apt update
sudo apt install ffmpeg libportaudio2 xclip git
# для Wayland вместо xclip:
# sudo apt install wl-clipboard
```

#### macOS
```bash
brew install ffmpeg portaudio git
```
После первого запуска система попросит разрешения:
- **Микрофон** — разрешите;
- **Универсальный доступ** (для вставки текста) — разрешите для терминала.

### Шаг 2. Клонировать и поставить зависимости

```bash
git clone https://github.com/Franc-Macon/Giga-Speech.git
cd Giga-Speech

# Создать виртуальное окружение

python3 -m venv .venv

# Активировать виртуальное окружение

source .venv/bin/activate   # Linux/macOS

.\venv\Scripts\Activate.ps1    # Windows

#  Установить torch
#  Для обработки на процессоре

pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu

# Для обработки на видеокарте только Windows/Linux с NVIDIA CUDA

pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128

# Установить GigaAM +  зависимости

pip install -r requirements.txt
```

### Шаг 3. Проверка установки - диктовка после зажатия клавиши. 

```bash
python dictation.py
```

### Шаг 4. Активация диктовки посредством голосовой команды. 

```bash
python wake_dictation.py
```

При первом запуске скрипт скачает веса модели `v4_rnnt` ~ 500 МБ (`multilingual_v2_rnnt` ~ 2 ГБ) и VAD (~5 МБ). Когда услышите короткий звук — всё готово.

#### Горячие клавиши

| Действие | Клавиша |
|---|---|
| Начать запись | **зажать** `Ctrl + Shift + Space` (или тапнуть, если `HOLD_MODE = False`) |
| Вставить текст | отпустить клавишу |
| Выйти | `Ctrl + Alt + Q` |

#### Настройки  в начале файла `dictation.py`.

`HOTKEY` = "ctrl+shift+space" - Горячая клавиша по умолчанию

`MODEL`  = "v4_rnnt"  - русский-английский по умолчанию,  либо `multilingual_v2_rnnt` - остальные языки

### Если хотите настроить активацию диктовки при помощи голосовой команды, :

#### Настройки  в начале файла `wake_dictation.py`:

`WAKE_PHRASES`   = ["гига начинаем диктовку", "гига начинаем запись"] # Добавьте вашу собственную фразу для активации диктовки. 

`WAKE_WORD`      = "гига"                                             # слово-активация. 

`STOP_PHRASE`    = "гига стоп"                                        #  добавьте вашу собственную стоп-фразу. 

`STOP_WORDS`     = {"стоп", "гига стоп", "остановись", "закончили"}   # Ваши собственные стоп-слова. 

### Шаг 5 (опционально).  Возможность настроить автозапуск при старте системы

#### Windows — через Планировщик задач

```powershell
$py     = "C:\путь\к\pythonw.exe"   # безоконная версия интерпретатора
$script = "C:\путь\к\dictation.py"  # либо, если хотите опцию диктовки при помощи голосовой команды, то к файлу wake_dictation.py 
$user   = "$env:USERDOMAIN\$env:USERNAME"

$action    = New-ScheduledTaskAction -Execute $py -Argument ('"{0}"' -f $script)
$trigger   = New-ScheduledTaskTrigger -AtLogOn -User $user
$settings  = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries `
             -DontStopIfGoingOnBatteries -StartWhenAvailable `
             -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited

Register-ScheduledTask -TaskName "GigaAM Dictation" -Action $action -Trigger $trigger `
  -Settings $settings -Principal $principal
```

Выйти из фонового экземпляра — `Ctrl + Alt + Q`, либо `Ctrl + С`

#### Linux — через systemd

Создайте `~/.config/systemd/user/giga-speech.service`:
```ini
[Unit]
Description=GigaAM dictation
[Service]
ExecStart=путь/к/dictation.py     # либо, если хотите опцию диктовки при помощи голосовой команды, то к файлу wake_dictation.py 
WorkingDirectory=%h/giga-speech
Restart=on-failure
[Install]
WantedBy=graphical-session.target
```
Затем:
```bash
systemctl --user enable --now giga-speech
```

#### macOS
Добавьте `python3 dictation.py`  либо `python3 wake_dictation.py`в **Системные настройки → Основные → Элементы входа**.

### Если что-то не так

| Симптом | Решение |
|---|---|
| `ffmpeg: command not found` | ffmpeg не в `PATH` |
| `PortAudio library not found` | `sudo apt install libportaudio2` / `brew install portaudio` |
| Текст не вставляется | Нет разрешения на микрофон (mac) или не запущен `xclip` (Linux) |
| Клавиатура не реагирует на Linux | `keyboard` требует root; используйте `pynput` |
| Двойная вставка | Два экземпляра скрипта; скрипт сам блокирует повторный запуск |
|Микрофон не найден — жду подключения…|Норма, если микрофон ещё не подключён. Скрипт подхватит его автоматически в течение ~10 с после подключения|
|После перезагрузки нет вставки|Проверьте, что микрофон назначен устройством по умолчанию и устройством связи по умолчанию; скрипт слушает именно его|
|Фраза, записанная посредством голосовой активации не вставляется на место курсора. |Диктовка не активирована. Повторить фразу активации. Либо подождать, голосовая активация работает медленнее. |

## Благодарности
Модель — GigaAM (MIT), salute-developers.
Проект неофициальный и не связан с авторами GigaAM.

Qwen4 Max

## Лицензия
MIT
