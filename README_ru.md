# GigaAM Dictation

Офлайн push-to-talk диктовка на русском языке для Windows.
Зажимаете ctrl+shift+space — говорите — отпускаете: текст вставляется в любое приложение на место курсора.
Распознавание локальное, ничего не уходит в сеть.

## Возможности
- потоковое распознавание GigaAM v4 (стриминг 160/320/640 мс)
- уточнение фразы полноконтекстной моделью перед вставкой
- preroll/tail, чтобы не обрезались первый и последний слоги
- фоновый режим без окна и автозапуск при входе в Windows

## Требования
- Windows 10/11, Python 3.10+ (проверено на 3.14)
- ffmpeg в PATH
- ~2 ГБ ОЗУ (CPU достаточно, GPU опционально)

## Установка

# Windows
pip install -r requirements.txt             

# Linux
sudo apt install ffmpeg libportaudio2 xclip  # (wl-clipboard вместо xclip на Wayland)
pip install -r requirements.txt pynput

# macOS
brew install ffmpeg portaudio
pip install -r requirements.txt pynput

# GPU - CUDA (опционально):
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128

## Благодарности
Модель — GigaAM (MIT), salute-developers.
Проект неофициальный и не связан с авторами GigaAM.
Qwen4 Max

## Лицензия
MIT
