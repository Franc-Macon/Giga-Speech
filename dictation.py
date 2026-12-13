#!/usr/bin/env python3
"""Offline push-to-talk dictator on GigaAM v4. Windows / Linux / macOS."""
import collections, queue, socket, sys, tempfile, threading, time
from pathlib import Path

import pyperclip
import sounddevice as sd
import soundfile as sf
import torch
import gigaam

# ------------------------- Settings -------------------------
HOTKEY          = "ctrl+shift+space"   # hold = recording, release = incert
HOLD_MODE       = True                 # False: tap — start, tap — stop
EXIT_HOTKEY     = "ctrl+alt+q"
SUPPRESS_HOTKEY = False                # True: prevent the combination from reaching the application (keyboard backend)
RESTORE_CLIP    = True
KEYS_BACKEND    = "auto"               # "keyboard" | "pynput" | "auto"

IS_WIN = sys.platform == "win32"
IS_MAC = sys.platform == "darwin"
PASTE_HOTKEY = "cmd+v" if IS_MAC else "ctrl+v"   # in terminals: "ctrl+shift+v"

MODEL        = "v4_rnnt"
FUTURE_MS    = 320
HEAD         = "e2e"
REFINE       = True
PREVIEW      = True
DEVICE_INDEX = None
SR           = 16000
BLOCK_MS     = 50
PREROLL_SEC  = 0.3
TAIL_SEC     = 0.4
MIN_SEC      = 0.25
LOG          = Path("dictation_log.txt")
LOCK_PORT    = 54329
# -------------------------------------------------------------

_lock = socket.socket()                 # protection against double execution (все ОС)
try:
    _lock.bind(("127.0.0.1", LOCK_PORT))
except OSError:
    raise SystemExit(0)

_ALIAS = {"control": "ctrl", "option": "alt", "super": "cmd", "meta": "cmd",
          "win": "cmd", "windows": "cmd", "spacebar": "space"}


def norm(combo):
    return tuple(_ALIAS.get(p.strip().lower(), p.strip().lower()) for p in combo.split("+"))


class KeyboardBackend:
    name = "keyboard"

    def __init__(self):
        import keyboard
        self.k = keyboard
        if SUPPRESS_HOTKEY:
            self.k.add_hotkey(HOTKEY, lambda: None, suppress=True)

    def is_pressed(self, combo):
        try:
            return self.k.is_pressed(combo)
        except (ValueError, KeyError):
            return False

    def send(self, combo):
        self.k.send(combo)


class PynputBackend:
    name = "pynput"

    def __init__(self):
        from pynput import keyboard as pk
        self.pk, self.ctrl, self.pressed = pk, pk.Controller(), set()
        K = pk.Key
        self.map = {K.space: "space", K.enter: "enter", K.tab: "tab", K.esc: "esc"}
        for base in ("ctrl", "shift", "alt", "cmd"):
            for suffix in ("", "_l", "_r"):
                key = getattr(K, base + suffix, None)
                if key is not None:
                    self.map[key] = base
        for i in range(1, 13):
            self.map[getattr(K, "f%d" % i)] = "f%d" % i
        self.listener = pk.Listener(on_press=self._press, on_release=self._release)
        self.listener.daemon = True
        self.listener.start()

    def _name(self, key):
        if key in self.map:
            return self.map[key]
        ch = getattr(key, "char", None)
        return ch.lower() if ch else None

    def _press(self, key):
        n = self._name(key)
        if n:
            self.pressed.add(n)

    def _release(self, key):
        n = self._name(key)
        if n:
            self.pressed.discard(n)

    def is_pressed(self, combo):
        return all(p in self.pressed for p in norm(combo))

    def _key(self, name):
        K = self.pk.Key
        special = {"ctrl": K.ctrl, "shift": K.shift, "alt": K.alt, "cmd": K.cmd,
                   "space": K.space, "enter": K.enter, "tab": K.tab, "esc": K.esc}
        if name in special:
            return special[name]
        if name.startswith("f") and name[1:].isdigit():
            return getattr(K, name)
        return name

    def send(self, combo):
        keys = [self._key(p) for p in norm(combo)]
        for k in keys:
            self.ctrl.press(k)
        for k in reversed(keys):
            self.ctrl.release(k)


def make_keys():
    order = [KEYS_BACKEND] if KEYS_BACKEND != "auto" else (
        ["keyboard"] if IS_WIN else ["pynput", "keyboard"])
    err = None
    for name in order:
        try:
            return KeyboardBackend() if name == "keyboard" else PynputBackend()
        except Exception as e:
            err = e
    raise SystemExit(f"Keyboard backend unavailable: {err}\n"
                     "Install pynput (Linux/macOS) or keyboard (Windows).")


def wait_modifiers_up(keys, timeout=1.5):
    """Do not perform the paste operation while Ctrl, Shift, Alt, or Cmd are physically held down — otherwise, Ctrl+V would become Ctrl+Shift+V."""
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not any(keys.is_pressed(m) for m in ("ctrl", "shift", "alt", "cmd")):
            return
        time.sleep(0.02)


def paste(keys, text):
    try:
        old = pyperclip.paste()
    except Exception:
        old = ""
    try:
        pyperclip.copy(text)
    except Exception as e:
        print(f"[clipboard is unavailable: {e}]", file=sys.stderr)
        return
    wait_modifiers_up(keys)
    time.sleep(0.06)
    keys.send(PASTE_HOTKEY)
    if RESTORE_CLIP:
        def restore():
            time.sleep(0.7)
            try:
                pyperclip.copy(old)
            except Exception:
                pass
        threading.Thread(target=restore, daemon=True).start()


def beep():
    if IS_WIN:
        import winsound
        winsound.Beep(880, 120)
    else:
        print("\a", end="", flush=True)


def text_of(res):
    return (res[HEAD] if isinstance(res, dict) else res).text


def main():
    if sys.stdout is None:
        sys.stdout = sys.stderr = LOG.with_suffix(".out.txt").open(
            "a", encoding="utf-8", buffering=1)
    else:
        sys.stdout.reconfigure(encoding="utf-8")

    device = "cuda" if torch.cuda.is_available() else "cpu"
    stream = gigaam.load_model(MODEL, device=device, streaming=True, future_context_ms=FUTURE_MS)
    full = gigaam.load_model(MODEL, device=device) if REFINE else None
    tmp = Path(tempfile.gettempdir()) / "gigaam_dictation.wav"
    log = LOG.open("a", encoding="utf-8")
    keys = make_keys()
    q = queue.Queue(maxsize=20)

    def cb(indata, frames, t, status):
        if status and "input overflow" not in str(status):
            print(status, file=sys.stderr)
        try:
            q.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    block = int(SR * BLOCK_MS / 1000)
    dt = block / SR
    preroll = collections.deque(maxlen=max(1, int(PREROLL_SEC / dt)))
    tail_blocks = max(1, int(TAIL_SEC / dt))
    utt, buf, stats = [], [], {"voiced": 0.0}
    state, tail, prev_down, want = "idle", 0, False, False
    audio = {"obj": None, "dead": 0.0, "warned": False}

    def open_audio():
        """Переоткрыть поток на ТЕКУЩЕМ устройстве по умолчанию."""
        if audio["obj"] is not None:
            try:
                audio["obj"].stop(); audio["obj"].close()
            except Exception:
                pass
            audio["obj"] = None
        try:
            sd._terminate(); sd._initialize()   # обновить список устройств PortAudio
        except Exception:
            if not audio["warned"]:
                print("Микрофон не найден — жду подключения…", file=sys.stderr)
                audio["warned"] = True
            return False
        try:
            s = sd.InputStream(device=DEVICE_INDEX, samplerate=SR, channels=1,
                               dtype="float32", blocksize=block,
                               callback=cb, latency="high")
            s.start()
            audio["obj"] = s
            audio["dead"] = 0.0
            idx = DEVICE_INDEX if DEVICE_INDEX is not None else sd.default.device[0]
            print(f"Микрофон: {sd.query_devices(idx, 'input')['name']}")
            audio["warned"] = False
            beep()
            return True
        except Exception as e:
            print(f"Микрофон недоступен: {e}", file=sys.stderr)
            return False

    def feed(w):
        utt.append(w)
        if float(w.pow(2).mean().sqrt()) > 0.008:
            stats["voiced"] += dt
        piece = text_of(stream.transcribe_partial(w))
        if piece:
            buf.append(piece)
            if PREVIEW:
                print(piece, end="", flush=True)

    def finalize():
        buf.append(text_of(stream.flush()))
        text = "".join(buf).strip()
        enough = stats["voiced"] >= MIN_SEC
        if REFINE and enough:
            sf.write(str(tmp), torch.cat(utt).numpy(), SR)
            if len(utt) * dt <= 28:
                text = text_of(full.transcribe(str(tmp))).strip()
            else:
                res = full.transcribe_longform(str(tmp), fr_batch_size=8)
                segs = (res[HEAD] if isinstance(res, dict) else res).segments
                text = " ".join(s.text for s in segs).strip()
        if PREVIEW:
            print()
        if text and enough:
            paste(keys, text + " ")
            log.write(text + "\n"); log.flush()
            print(f"→ {text}")
        stream.reset_state()
        utt.clear(); buf.clear(); stats["voiced"] = 0.0

    print(f"Platform: {sys.platform}, keys: {keys.name}, device: {device}")
    print(f"{HOTKEY} — запись; {EXIT_HOTKEY} — выход.")
    open_audio()

    running, idle = True, 0.0
    try:
        while running:
            try:
                wav = torch.from_numpy(q.get(timeout=0.5))
            except queue.Empty:
                if keys.is_pressed(EXIT_HOTKEY):
                    break
                idle += 0.5
                if idle >= 10.0:            # поток молчит — переоткрываем
                    open_audio()
                    idle = 0.0
                continue
            idle = 0.0

            if float(wav.abs().max()) > 0.0:
                audio["dead"] = 0.0        # сигнал есть, устройство живое
            else:
                audio["dead"] += dt        # ровно нули — подозрительно

            if keys.is_pressed(EXIT_HOTKEY):
                break
            down = keys.is_pressed(HOTKEY)
            if HOLD_MODE:
                want = down
            else:
                if down and not prev_down:
                    want = not want
                prev_down = down

            if state == "idle":
                preroll.append(wav)
                if want:
                    if audio["dead"] >= 1.0:   # слушали пустой вход → переоткрыть
                        print("Нет сигнала — переключаюсь на активное устройство",
                              file=sys.stderr)
                        open_audio()
                        preroll.clear()
                        time.sleep(0.2)
                        while not q.empty():
                            preroll.append(torch.from_numpy(q.get_nowait()))
                    stream.reset_state()
                    utt.clear(); buf.clear(); stats["voiced"] = 0.0
                    if PREVIEW:
                        print("● ", end="", flush=True)
                    for w in preroll:
                        feed(w)
                    preroll.clear()
                    state = "rec"
            elif state == "rec":
                feed(wav)
                if not want:
                    state, tail = "tail", tail_blocks
            else:
                feed(wav)
                tail -= 1
                if tail <= 0:
                    finalize()
                    state, want = "idle", False
    except KeyboardInterrupt:
        pass
    finally:
        if audio["obj"] is not None:
            try:
                audio["obj"].stop(); audio["obj"].close()
            except Exception:
                pass
        log.close()
        print("Exit.")


if __name__ == "__main__":
    main()

