# GigaAM Speech

A cross-platform STT utility for speech-to-text conversion using the GigaAM model
Press Ctrl+Shift+Space — speak — release: text is inserted into any application at the cursor position.
Local recognition, nothing goes to the network, fully open source.

## Features

- Supported languages: Russian, English, German, Spanish, French, Danish, Italian, Polish, Portuguese, Romanian, Azerbaijani, Bashkir, Belarusian, Armenian, Georgian, Kyrgyz, Kazakh, Tajik, Turkmen, Tatar, Uzbek
- Two models to choose from: `v4_rnnt` — Russian, English, `multilingual_v2_rnnt` — multilingual.
- GigaAM v4 streaming recognition (160/320/640 ms)
- Background mode without a window and auto-start upon system login.
- Phrase refinement using a full-context model before insertion.
- preroll/tail, so the first and last syllables are not cut off.
- Automatically detects the microphone connected after script launch and reopens the stream when the default device changes.

## Installation

### Requirements

- **OS:** Windows 10/11, Linux (X11) or macOS
- **Python:** 3.10 or newer, optimally Python 3.12 - https://www.python.org/downloads/
- **ffmpeg** in `PATH` (required for recognition)
- GigaAM - no need to compile, it is available in requirements.txt https://github.com/salute-developers/GigaAM/blob/main/README_ru.md
- ~2 GB RAM for models (more if enabling phrase refinement)
- **Optional:** NVIDIA GPU with CUDA — for acceleration; otherwise, speech processing is handled by the CPU

### Step 1. System Dependencies

#### Windows

**ffmpeg**. Download a ready binary (e.g., [gyan.dev/ffmpeg/builds](https://www.gyan.dev/ffmpeg/builds/)) and add the `bin` folder to the `PATH` environment variable.

Verify in a new terminal window:
```powershell
ffmpeg -version
```

#### Linux
```bash
sudo apt update
sudo apt install ffmpeg libportaudio2 xclip git
# for Wayland instead of xclip:
# sudo apt install wl-clipboard
```

#### macOS
```bash
brew install ffmpeg portaudio git
```
After the first run, the system will ask for permissions:
- **Microphone** — grant permission;
- **Universal Access** (for text insertion) — grant permission for the terminal.

### Step 2. Clone and Install Dependencies

```bash
git clone https://github.com/Franc-Macon/Giga-Speech.git
cd Giga-Speech

# Create a virtual environment

python3 -m venv .venv

# Activate the virtual environment

source .venv/bin/activate   # Linux/macOS

.\venv\Scripts\Activate.ps1    # Windows

# Install torch
# For CPU processing

pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu

# For GPU processing only on Windows/Linux with NVIDIA CUDA

pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128

# Install GigaAM + dependencies

pip install -r requirements.txt
```

### Step 3. Verification

```bash
python dictation.py
```

On the first run, the script downloads the `v4_rnnt` model weights (~500 MB) (`multilingual_v2_rnnt` ~ 2 GB) and VAD (~5 MB). When you hear a short sound — everything is ready.

### Hotkeys

| Action | Key |
|---|---|
| Start recording | **press** `Ctrl + Shift + Space` (or tap, if `HOLD_MODE = False`) |
| Insert text | release the key |
| Exit | `Ctrl + Alt + Q` |

Settings are in the beginning of the file `dictation.py`.

`HOTKEY` = "ctrl+shift+space" - Default hotkey

`MODEL` = "v4_rnnt" - Russian-English by default, or `multilingual_v2_rnnt` - all other languages

### Step 4 (optional). Ability to configure auto-start upon system boot

#### Windows — via Task Scheduler

```powershell
$py     = "C:\path\to\pythonw.exe"   # non-interactive interpreter
$script = "C:\path\to\dictation.py"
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

#### Linux — via systemd

Create `~/.config/systemd/user/giga-speech.service`:
```ini
[Unit]
Description=GigaAM dictation
[Service]
ExecStart=path/to/dictation.py
Restart=on-failure
[Install]
WantedBy=graphical-session.target
```
Then:
```bash
systemctl --user enable --now giga-speech
```

#### macOS
Add `python3 dictation.py` to **System Settings → General → Login Items**.

### If something goes wrong

| Symptom | Solution |
|---|---|
| `ffmpeg: command not found` | ffmpeg is not in `PATH` |
| `PortAudio library not found` | `sudo apt install libportaudio2` / `brew install portaudio` |
| Text is not inserted | No microphone permission (mac) or `xclip` is not running (Linux) |
| Keyboard does not respond on Linux | `keyboard` requires root; use `pynput` |
| Double insertion | Two instances of the script; the script automatically blocks re-runs |
| Microphone not found — waiting for connection… | Normal, if the microphone is not yet connected. The script will automatically pick it up within ~10s after connection |
| No insertion after reboot | Check that the microphone is assigned to the default device and communication device; the script listens to the correct one |

## Acknowledgements
The model — GigaAM (MIT), salute-developers.
The project is unofficial and not associated with the GigaAM authors.

Qwen4 Max

## License
MIT
