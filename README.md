# GigaAM Speech

A cross-platform STT utility for converting speech to text using the GigaAM model.
Press and hold ctrl+shift+space — speak — release: the text is inserted into any application at the cursor position; there is also the option to start/stop dictation by voice command. (By default the phrase to start dictation is: "Giga, let's start recording", "Giga, let's start dictation". To stop recording: "Giga stop")
Recognition is local, nothing is sent to the network, fully open source.

## Features

- Supported languages: Russian, English, German, Spanish, French, Danish, Italian, Polish, Portuguese, Romanian, Azerbaijani, Bashkir, Belarusian, Armenian, Georgian, Kyrgyz, Kazakh, Tajik, Turkmen, Tatar, Uzbek
- Two models to choose from: `v4_rnnt` — Russian, English, `multilingual_v2_rnnt` — multilingual.
- Streaming recognition for GigaAM v4 (streaming at 160/320/640 ms)
- Background mode without a window and autostart on login.
- Phrase refinement with a full-context model before insertion
- preroll/tail so that the first and last syllables are not cut off
- Automatically picks up a microphone connected after the script starts, and reopens the stream when the default device changes.
- There is an option to dictate using push-to-talk, i.e. holding a key, or via a voice command.

## Installation

### Requirements

- **OS:** Windows 10/11, Linux (X11) or macOS
- **Python:** 3.10 or newer, ideally Python 3.12 — https://www.python.org/downloads/
- **ffmpeg** in `PATH` (needed for recognition)
- GigaAM — no need to install it, it's in requirements.txt https://github.com/salute-developers/GigaAM/blob/main/README_ru.md
- **~2 GB of RAM** for the models (more — if enabling refinement)
- **Optional:** an NVIDIA GPU with CUDA — for acceleration; in the absence of a GPU, speech processing is handled by the CPU

### Step 1. System dependencies

#### Windows

**ffmpeg**. Download a ready-to-use binary (e.g. [gyan.dev/ffmpeg/builds](https://www.gyan.dev/ffmpeg/builds/)) and add the `bin` folder to the `PATH` environment variable.

Check in a new terminal window:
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
After the first launch the system will ask for permissions:
- **Microphone** — allow it;
- **Accessibility** (for text insertion) — allow it for the terminal.

### Step 2. Clone and install dependencies

```bash
git clone https://github.com/Franc-Macon/Giga-Speech.git
cd Giga-Speech

# Create a virtual environment

python3 -m venv .venv

# Activate the virtual environment

source .venv/bin/activate   # Linux/macOS

.\venv\Scripts\Activate.ps1    # Windows

#  Install torch
#  For processing on the CPU

pip install torch torchaudio --index-url https://download.pytorch.org/whl/cpu

# For processing on the GPU, Windows/Linux with NVIDIA CUDA only

pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128

# Install GigaAM + dependencies

pip install -r requirements.txt
```

### Step 3. Verify the installation — dictation after holding a key.

```bash
python dictation.py
```

### Step 4. Activating dictation via a voice command.

```bash
python wake_dictation.py
```
On first launch the script downloads the `v4_rnnt` model weights (~500 MB) (`multilingual_v2_rnnt` ~ 2 GB) and VAD (~5 MB). When you hear a short sound — everything is ready.

#### Hotkeys

| Action | Key |
|---|---|
| Start recording | **hold** `Ctrl + Shift + Space` (or tap it, if `HOLD_MODE = False`) |
| Insert text | release the key |
| Exit | `Ctrl + Alt + Q` |

#### Settings at the top of the file `dictation.py`.

`HOTKEY` = "ctrl+shift+space" - the default hotkey

`MODEL`  = "v4_rnnt"  - Russian-English by default,  or `multilingual_v2_rnnt` - the other languages

### If you want to configure dictation activation via a voice command:

#### Settings at the top of the file `wake_dictation.py`:

`WAKE_PHRASES`   = ["гига начинаем диктовку", "гига начинаем запись"] # Add your own phrase to activate dictation. 

`WAKE_WORD`      = "гига"                                             # the wake word. 

`STOP_PHRASE`    = "гига стоп"                                        # add your own stop phrase. 

`STOP_WORDS`     = {"стоп", "гига стоп", "остановись", "закончили"}   # Your own stop words. 

### Step 5 (optional). Configuring autostart at system boot

#### Windows — via Task Scheduler

```powershell
$py     = "C:\path\to\pythonw.exe"   # the windowless version of the interpreter
$script = "C:\path\to\dictation.py"  # or, if you want the dictation-by-voice-command option, to the file wake_dictation.py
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

Exit from the background instance — `Ctrl + Alt + Q`, or `Ctrl + C`

#### Linux — via systemd

Create `~/.config/systemd/user/giga-speech.service`:
```ini
[Unit]
Description=GigaAM dictation
[Service]
ExecStart=/path/to/dictation.py     # or, if you want the dictation-by-voice-command option, to the file wake_dictation.py
WorkingDirectory=%h/giga-speech
Restart=on-failure
[Install]
WantedBy=graphical-session.target
```
Then:
```bash
systemctl --user enable --now giga-speech
```

#### macOS
Add `python3 dictation.py` or `python3 wake_dictation.py` to **System Settings → General → Login Items**.

### If something goes wrong

| Symptom | Solution |
|---|---|
| `ffmpeg: command not found` | ffmpeg is not in `PATH` |
| `PortAudio library not found` | `sudo apt install libportaudio2` / `brew install portaudio` |
| Text is not inserted | No microphone permission (mac) or `xclip` is not running (Linux) |
| The keyboard doesn't respond on Linux | `keyboard` requires root; use `pynput` |
| Double insertion | Two instances of the script; the script blocks re-running by itself |
|Microphone not found — waiting for it to connect…|Normal if the microphone isn't connected yet. The script will pick it up automatically within ~10 s after connecting|
|No insertion after a reboot|Check that the microphone is set as the default input and the default communication device; the script listens to exactly that one|
|The phrase recorded via voice activation is not inserted at the cursor position. |Dictation was not activated. Repeat the activation phrase. Or wait — voice activation is slower to respond. |

## Acknowledgments
The model — GigaAM (MIT), salute-developers.
This project is unofficial and not affiliated with the authors of GigaAM.

Qwen4 Max

## License
MIT
