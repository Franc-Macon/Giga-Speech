#!/usr/bin/env python3
"""Диктовка по кодовой фразе (GigaAM v4). Запуск: python wake_dictation.py [--debug]"""
import collections, os, queue, sys, tempfile, time, traceback
from difflib import SequenceMatcher
from pathlib import Path

import sounddevice as sd
import soundfile as sf
import torch
import gigaam

from dictation import (make_keys, paste, beep, text_of, MODEL, HEAD, SR, BLOCK_MS,
                       FUTURE_MS, DEVICE_INDEX, HOTKEY, EXIT_HOTKEY, REFINE)

WAKE_PHRASES   = ["гига начинаем диктовку", "гига начинаем запись"] # Add your own command for starting dictation here.
WAKE_WORD      = "гига"                                             # Add your own wake word
STOP_PHRASE    = "гига стоп"                                        # Add your own stop shrase
STOP_WORDS     = {"стоп", "гига стоп", "остановись", "закончили"}   # Add your own stop words
WAKE_SCORE     = 0.78
WAKE_WORD_MIN  = 0.75
STOP_SCORE     = 0.80
ARM_SEC        = 0.5
DICT_SILENCE   = 2.5
SESSION_IDLE   = 20.0
WAKE_SILENCE   = 1.5
WAKE_MAX_SEC   = 12.0
DICT_MAX_SEC   = 28.0
VAD_EVERY      = 0.3
VAD_WIN        = 1.0
VAD_ON         = 0.55
VAD_OFF        = 0.40
VAD_SPEECH     = 0.55
START_CHECKS   = 1
MIN_VOICED_SEC = 0.7
MIN_WORDS      = 2
PREROLL_SEC    = 0.3
CPU_THREADS    = 4
SESSION_CHECKS = 2       # подряд срабатываний VAD для возобновления
VAD_ON_SESSION = 0.70    # порог возобновления строже, чем для кодовой фразы
REPLACEMENTS   = {}
FILLERS = {"mm hmm", "mmhmm", "hmm hmm", "ага ага", "да да", "так так",
           "okay okay", "oh oh", "ай ай"}
LOG   = Path("wake_log.txt")
DEBUG = "--debug" in sys.argv


def norm_text(s):
    s = s.lower().replace("ё", "е")
    return " ".join("".join(c if c.isalnum() or c.isspace() else " " for c in s).split())


def compact(s):
    return "".join(ch.lower()[:1] for ch in s if ch.isalnum()).replace("ё", "е")


def phrase_score(text, phrase):
    c, t = compact(text)[-80:], compact(phrase)
    if not c or not t:
        return 0.0
    best = 0.0
    for k in range(max(1, len(t) - 4), len(t) + 5):
        if k > len(c):
            continue
        for i in range(len(c) - k + 1):
            r = SequenceMatcher(None, c[i:i + k], t).ratio()
            if r > best:
                best = r
    return best


def strip_tail_phrase(text, phrase, threshold):
    pairs = [(i, ch.lower()[:1]) for i, ch in enumerate(text) if ch.isalnum()]
    if not pairs:
        return text, False
    c = "".join(ch for _, ch in pairs).replace("ё", "е")
    t = compact(phrase)
    if not t:
        return text, False
    lo = max(0, len(c) - len(t) - 12)
    best, bi = 0.0, None
    for k in range(max(1, len(t) - 3), len(t) + 4):
        if k > len(c):
            continue
        for i in range(lo, len(c) - k + 1):
            r = SequenceMatcher(None, c[i:i + k], t).ratio()
            if r > best:
                best, bi = r, i
    if best >= threshold and bi is not None:
        return text[:pairs[bi][0]].rstrip(" ,.;:-"), True
    return text, False


def apply_repl(text):
    for a, b in REPLACEMENTS.items():
        text = text.replace(a, b)
    return text


def main():
    if sys.stdout is None:
        sys.stdout = sys.stderr = LOG.with_suffix(".out.txt").open(
            "a", encoding="utf-8", buffering=1)
    else:
        sys.stdout.reconfigure(encoding="utf-8")
    torch.set_num_threads(CPU_THREADS)

    device = "cuda" if torch.cuda.is_available() else "cpu"
    stream = gigaam.load_model(MODEL, device=device, streaming=True, future_context_ms=FUTURE_MS)
    full = gigaam.load_model(MODEL, device=device) if REFINE else None
    vad = gigaam.load_model("vad", device=device)
    keys = make_keys()
    tmp = Path(tempfile.gettempdir()) / "gigaam_wake.wav"
    log = LOG.open("a", encoding="utf-8")
    q = queue.Queue(maxsize=30)

    def cb(indata, frames, t, status):
        if status and "input overflow" not in str(status):
            print(status, file=sys.stderr)
        try:
            q.put_nowait(indata[:, 0].copy())
        except queue.Full:
            pass

    block = int(SR * BLOCK_MS / 1000)
    dt = block / SR
    preroll_n = max(1, int(PREROLL_SEC / dt))
    ring = collections.deque(maxlen=max(2, int(1.5 / dt)))
    utt, buf = [], []
    voiced = {"sec": 0.0}
    m = {"text": "", "score": 0.0, "call": 0.0}
    d = {"text": ""}
    state, cut, arm_left, hot = "listen", 0, 0, 0
    prob, since_vad, silence, utter_sec, session_left = 0.0, 0.0, 0.0, 0.0, 0.0

    def feed(w):
        utt.append(w)
        piece = text_of(stream.transcribe_partial(w))
        if not piece:
            return
        if state == "dict":
            if not buf:
                piece = piece.lstrip(" .,;:!?-—")
                if not piece:
                    return
            buf.append(piece)
            print(piece, end="", flush=True)
        elif state == "wake":
            buf.append(piece)

    def start(new_state):
        nonlocal state, cut, silence, utter_sec
        stream.reset_state()
        utt.clear(); buf.clear(); voiced["sec"] = 0.0
        m["text"], m["score"], m["call"] = "", 0.0, 0.0
        d["text"] = ""
        state, cut, silence, utter_sec = new_state, 0, 0.0, 0.0
        for w in list(ring)[-preroll_n:]:
            feed(w)

    def finish():
        nonlocal state, cut, session_left
        buf.append(text_of(stream.flush()))
        draft = "".join(buf).strip()
        draft, stopped = strip_tail_phrase(draft, STOP_PHRASE, STOP_SCORE)
        if norm_text(draft) in STOP_WORDS:
            stopped, draft = True, ""
        ok = (voiced["sec"] >= MIN_VOICED_SEC
              and len(draft.split()) >= MIN_WORDS
              and norm_text(draft) not in FILLERS)
        text = draft
        if ok:
            audio = utt[cut:] if cut < len(utt) else utt
            if REFINE and audio:
                sf.write(str(tmp), torch.cat(audio).numpy(), SR)
                if len(audio) * dt <= 28:
                    text = text_of(full.transcribe(str(tmp))).strip()
                else:
                    res = full.transcribe_longform(str(tmp), fr_batch_size=8)
                    segs = (res[HEAD] if isinstance(res, dict) else res).segments
                    text = " ".join(s.text for s in segs).strip()
                text, stopped2 = strip_tail_phrase(text, STOP_PHRASE, STOP_SCORE)
                stopped = stopped or stopped2
            text = apply_repl(text.strip())
        print()
        if ok and text:
            paste(keys, text + " ")
            log.write(text + "\n"); log.flush()
            print(f"→ {text}", flush=True)
        elif DEBUG:
            print(f"[пропуск: речь {voiced['sec']:.1f}с, слов {len(draft.split())}]", flush=True)
        stream.reset_state()
        utt.clear(); buf.clear(); voiced["sec"] = 0.0; cut = 0
        if stopped:
            state, session_left = "listen", 0.0
            print("… сплю, жду кодовую фразу", flush=True)
        else:
            state = "session"
            if ok:
                session_left = SESSION_IDLE
                print(f"‖ пауза, сессия ещё {SESSION_IDLE:.0f} с", flush=True)

    print(f"Фраза: «{WAKE_PHRASES[0]}». Стоп: «{STOP_PHRASE}». Выход: {EXIT_HOTKEY}")
    print(f"device={device}, потоков={CPU_THREADS}, порог={WAKE_SCORE}, VAD={VAD_ON}")
    print("Индикаторы:  ·  слышу речь   ●  диктую   ‖  пауза   …  сплю\n", flush=True)
    try:
        with sd.InputStream(device=DEVICE_INDEX, samplerate=SR, channels=1,
                            dtype="float32", blocksize=block, callback=cb, latency="high"):
            beep()
            while True:
                try:
                    wav = torch.from_numpy(q.get(timeout=0.5))
                except queue.Empty:
                    if keys.is_pressed(EXIT_HOTKEY):
                        break
                    continue
                if keys.is_pressed(EXIT_HOTKEY):
                    break
                ring.append(wav)

                fresh = False
                since_vad += dt
                if since_vad >= VAD_EVERY:
                    since_vad, fresh = 0.0, True
                    p = vad.speech_probs(torch.cat(list(ring))[-int(VAD_WIN * SR):])
                    if p.numel():
                        prob = float(p[-5:].mean())
                    if DEBUG:
                        print(f"\r[VAD {prob:.2f} {state}]    ", end="", flush=True)

                if state == "listen" or state == "session":
                    if state == "session":
                        session_left -= dt
                    if keys.is_pressed(HOTKEY):
                        start("dict"); beep(); print("● ", end="", flush=True)
                        continue
                    if fresh:
                        thr = VAD_ON if state == "listen" else VAD_ON_SESSION
                        hot = hot + 1 if prob > thr else 0
                    need = START_CHECKS if state == "listen" else SESSION_CHECKS
                    if hot >= need:
                        hot = 0
                        if state == "session":
                            start("dict"); print("● ", end="", flush=True)
                        else:
                            start("wake"); print("·", end="", flush=True)
                    elif state == "session" and session_left <= 0:
                        state = "listen"
                        print("\n… сплю, жду кодовую фразу", flush=True)
                    continue

                feed(wav)
                utter_sec += dt
                silence = 0.0 if prob > VAD_OFF else silence + dt
                if prob > VAD_SPEECH:
                    voiced["sec"] += dt

                if state == "arm":
                    arm_left -= 1
                    if arm_left <= 0:
                        cut = len(utt); buf.clear(); voiced["sec"] = 0.0
                        state, silence, utter_sec = "dict", 0.0, 0.0
                        beep(); print("● ", end="", flush=True)
                    continue

                full_text = "".join(buf)

                if state == "wake":
                    if full_text != m["text"]:
                        m["text"] = full_text
                        m["score"] = max(phrase_score(full_text, ph) for ph in WAKE_PHRASES)
                        m["call"] = phrase_score(full_text, WAKE_WORD)
                    if DEBUG and prob > 0.3:
                        print(f"[VAD {prob:.2f} {state}]", flush=True)
                    if m["score"] >= WAKE_SCORE and m["call"] >= WAKE_WORD_MIN:
                        state, arm_left = "arm", max(1, int(ARM_SEC / dt))
                    elif silence >= WAKE_SILENCE or utter_sec >= WAKE_MAX_SEC:
                        if DEBUG and prob > 0.3:
                            print(f"[VAD {prob:.2f} {state}]", flush=True)
                        stream.flush(); stream.reset_state()
                        utt.clear(); buf.clear(); state = "listen"
                    continue

                if state == "dict":
                    stopped = False
                    if full_text != d["text"]:
                        d["text"] = full_text
                        _, stopped = strip_tail_phrase(full_text, STOP_PHRASE, STOP_SCORE)
                    if stopped or silence >= DICT_SILENCE or utter_sec >= DICT_MAX_SEC:
                        finish()
    except KeyboardInterrupt:
        pass
    except Exception:
        traceback.print_exc()
    finally:
        log.close()
        print("Exit.")


if __name__ == "__main__":
    main()