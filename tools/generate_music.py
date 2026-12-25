#!/usr/bin/env python3
"""生成内置的四首圣诞颂歌（公版旋律 + 原创合成编曲），全部离线、无版权素材。

用法： python tools/generate_music.py
输出： assets/songs/01_jingle_bells.mp3 等 4 首 MP3 与 manifest.json
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

SR = 44100
ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "assets" / "songs"

NOTE_BASE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def n2m(name: str) -> int:
    """音名转 MIDI，例如 C4=60, F#4=66, Bb3=58。"""
    letter = name[0].upper()
    rest = name[1:]
    acc = 0
    while rest and rest[0] in "#b":
        acc += 1 if rest[0] == "#" else -1
        rest = rest[1:]
    octave = int(rest)
    return 12 * (octave + 1) + NOTE_BASE[letter] + acc


def m2hz(midi: float) -> float:
    return 440.0 * 2.0 ** ((midi - 69.0) / 12.0)


def fade_edges(sig: np.ndarray, attack: float = 0.003, release: float = 0.02) -> np.ndarray:
    n = len(sig)
    a = min(n, max(1, int(attack * SR)))
    r = min(n, max(1, int(release * SR)))
    sig[:a] *= np.linspace(0.0, 1.0, a) ** 0.7
    sig[-r:] *= np.linspace(1.0, 0.0, r) ** 0.8
    return sig


# ----------------------------------------------------------------------------
# 乐器音色（全部为加法/减法合成的原创音色）
# ----------------------------------------------------------------------------

def synth_celesta(midi: int, dur_s: float, vel: float = 1.0) -> np.ndarray:
    hz = m2hz(midi)
    total = max(dur_s, 0.12) + 1.15
    t = np.arange(int(total * SR)) / SR
    scale = float(np.clip((330.0 / hz) ** 0.25, 0.55, 1.35))
    sig = np.zeros_like(t)
    partials = [(1.0, 1.0, 0.80), (2.0, 0.30, 0.50), (3.01, 0.16, 0.33), (4.03, 0.08, 0.22), (5.42, 0.05, 0.16)]
    for ratio, amp, tau in partials:
        sig += amp * np.exp(-t / (tau * scale)) * np.sin(2 * math.pi * hz * ratio * t)
    sig *= 1.0 - np.exp(-t / 0.004)
    return fade_edges(sig, 0.002, 0.25) * 0.5 * vel


def synth_musicbox(midi: int, dur_s: float, vel: float = 1.0) -> np.ndarray:
    hz = m2hz(midi)
    total = max(dur_s, 0.2) + 1.35
    t = np.arange(int(total * SR)) / SR
    scale = float(np.clip((440.0 / hz) ** 0.22, 0.6, 1.3))
    sig = np.zeros_like(t)
    for ratio, amp, tau in [(1.0, 1.0, 1.05), (2.0, 0.34, 0.62), (3.0, 0.15, 0.36), (4.2, 0.08, 0.24), (5.4, 0.04, 0.15)]:
        sig += amp * np.exp(-t / (tau * scale)) * np.sin(2 * math.pi * hz * ratio * t)
    sig += 0.035 * np.exp(-t / 0.006) * np.sin(2 * math.pi * 5200 * t)  # 拨片起音
    sig *= 1.0 - np.exp(-t / 0.0025)
    return fade_edges(sig, 0.001, 0.3) * 0.48 * vel


def synth_glock(midi: int, dur_s: float, vel: float = 1.0) -> np.ndarray:
    hz = m2hz(midi)
    total = 1.9
    t = np.arange(int(total * SR)) / SR
    sig = np.zeros_like(t)
    for ratio, amp, tau in [(1.0, 1.0, 1.25), (2.76, 0.40, 0.62), (5.40, 0.18, 0.30), (8.93, 0.07, 0.15)]:
        sig += amp * np.exp(-t / tau) * np.sin(2 * math.pi * hz * ratio * t)
    sig *= 1.0 - np.exp(-t / 0.002)
    return fade_edges(sig, 0.001, 0.35) * 0.36 * vel


def synth_pluck(midi: int, dur_s: float, vel: float = 1.0) -> np.ndarray:
    """竖琴感拨弦：谐波丰富、指数衰减，适合分解和弦。"""
    hz = m2hz(midi)
    total = 1.05
    t = np.arange(int(total * SR)) / SR
    base_tau = float(np.clip(0.42 * (220.0 / hz) ** 0.28, 0.24, 0.62))
    sig = np.zeros_like(t)
    for k in range(1, 7):
        amp = 1.0 / (k ** 1.25)
        tau = base_tau / (1.0 + 0.42 * (k - 1))
        sig += amp * np.exp(-t / tau) * np.sin(2 * math.pi * hz * k * t + 0.12 * k)
    sig *= 1.0 - np.exp(-t / 0.003)
    return fade_edges(sig, 0.002, 0.2) * 0.42 * vel


def synth_bass(midi: int, dur_s: float, vel: float = 1.0) -> np.ndarray:
    hz = m2hz(midi)
    total = max(dur_s, 0.12) + 0.16
    n = int(total * SR)
    t = np.arange(n) / SR
    sig = 1.0 * np.sin(2 * math.pi * hz * t)
    sig += 0.32 * np.sin(2 * math.pi * 2 * hz * t + 0.2)
    sig += 0.12 * np.sin(2 * math.pi * 3 * hz * t + 0.4)
    a = int(0.014 * SR)
    env = np.ones(n)
    env[:a] = np.linspace(0, 1, a) ** 0.8
    env *= 0.70 + 0.30 * np.exp(-t / 0.35)
    r = int(min(len(t) - a, 0.14 * SR))
    if r > 0:
        env[-r:] *= np.linspace(1.0, 0.0, r) ** 1.4
    return fade_edges(sig * env, 0.001, 0.01) * 0.44 * vel


def synth_pad(midi: int, dur_s: float, vel: float = 1.0, attack: float = 0.45, release: float = 1.1) -> np.ndarray:
    """温暖弦乐铺底，双声部微失谐。"""
    hz = m2hz(midi)
    total = max(dur_s, 0.2) + release
    n = int(total * SR)
    t = np.arange(n) / SR
    sig = np.zeros(n)
    for det, ph in [(-0.0018, 0.0), (0.0019, 1.3), (0.0004, 2.1)]:
        f = hz * (1.0 + det)
        for k in range(1, 6):
            sig += (1.0 / (k ** 1.75)) * np.sin(2 * math.pi * f * k * t + ph * k)
    sig *= 1.0 + 0.035 * np.sin(2 * math.pi * 4.7 * t)
    a = max(1, int(attack * SR))
    r = max(1, int(release * SR))
    env = np.ones(n)
    env[:a] = 0.5 - 0.5 * np.cos(np.linspace(0, math.pi, a))
    env[-r:] *= 0.5 + 0.5 * np.cos(np.linspace(0, math.pi, r))
    return sig * env * 0.085 * vel


def synth_strings(midi: int, dur_s: float, vel: float = 1.0, attack: float = 0.16, release: float = 0.55) -> np.ndarray:
    """更明亮的弦乐声部，用在副歌增强厚度。"""
    hz = m2hz(midi)
    total = max(dur_s, 0.15) + release
    n = int(total * SR)
    t = np.arange(n) / SR
    sig = np.zeros(n)
    for det, ph in [(-0.003, 0.3), (0.0026, 1.7), (0.0, 2.6)]:
        f = hz * (1.0 + det)
        for k in range(1, 8):
            sig += (1.0 / (k ** 1.3)) * np.sin(2 * math.pi * f * k * t + ph * k)
    a = max(1, int(attack * SR))
    r = max(1, int(release * SR))
    env = np.ones(n)
    env[:a] = 0.5 - 0.5 * np.cos(np.linspace(0, math.pi, a))
    env[-r:] *= 0.5 + 0.5 * np.cos(np.linspace(0, math.pi, r))
    return sig * env * 0.042 * vel


_JINGLE_VARIANTS: list[np.ndarray] = []


def _make_jingle_variants() -> None:
    rng = np.random.default_rng(20251225)
    for _ in range(10):
        dur = 0.19
        t = np.arange(int(dur * SR)) / SR
        sig = np.zeros_like(t)
        for _p in range(6):
            f = rng.uniform(2800, 6800)
            tau = rng.uniform(0.022, 0.075)
            sig += rng.uniform(0.35, 1.0) * np.exp(-t / tau) * np.sin(2 * math.pi * f * t + rng.uniform(0, 6.28))
        noise = rng.standard_normal(len(t)) * np.exp(-t / 0.024)
        sig = 0.28 * sig + 0.14 * noise
        sig *= 1.0 - np.exp(-t / 0.0025)
        _JINGLE_VARIANTS.append(fade_edges(sig, 0.001, 0.03) * 0.5)


_make_jingle_variants()


def synth_sleigh(vel: float = 1.0, variant: int = 0) -> np.ndarray:
    return _JINGLE_VARIANTS[variant % len(_JINGLE_VARIANTS)] * vel


# ----------------------------------------------------------------------------
# 编排缓冲
# ----------------------------------------------------------------------------

class Mix:
    def __init__(self, bpm: float, total_beats: float, tail: float = 4.0):
        self.bpm = float(bpm)
        self.beat_s = 60.0 / self.bpm
        self.n = int((total_beats * self.beat_s + tail) * SR)
        self.L = np.zeros(self.n, dtype=np.float64)
        self.R = np.zeros(self.n, dtype=np.float64)
        self._rng = np.random.default_rng(42)

    def add(self, beat: float, sig: np.ndarray, gain: float = 1.0, pan: float = 0.0) -> None:
        start = int(round(beat * self.beat_s * SR))
        if start >= self.n or start + len(sig) <= 0:
            return
        s0 = 0
        if start < 0:
            s0 = -start
            start = 0
        end = min(self.n, start + len(sig) - s0)
        seg = sig[s0:s0 + (end - start)]
        ang = (pan + 1.0) * math.pi / 4.0
        gl = gain * math.cos(ang) * 1.12
        gr = gain * math.sin(ang) * 1.12
        self.L[start:end] += seg * gl
        self.R[start:end] += seg * gr

    def add_note(self, kind: str, beat: float, midi: int, dur_beats: float, gain: float, pan: float = 0.0) -> None:
        dur_s = dur_beats * self.beat_s
        if kind == "celesta":
            sig = synth_celesta(midi, dur_s)
        elif kind == "musicbox":
            sig = synth_musicbox(midi, dur_s)
        elif kind == "glock":
            sig = synth_glock(midi, dur_s)
        elif kind == "pluck":
            sig = synth_pluck(midi, dur_s)
        elif kind == "bass":
            sig = synth_bass(midi, dur_s)
        elif kind == "pad":
            sig = synth_pad(midi, dur_s)
        elif kind == "strings":
            sig = synth_strings(midi, dur_s)
        else:
            raise ValueError(kind)
        self.add(beat, sig, gain, pan)

    def sleigh(self, beat: float, vel: float, pan: float = 0.0) -> None:
        variant = int(self._rng.integers(0, len(_JINGLE_VARIANTS)))
        self.add(beat, synth_sleigh(vel, variant), 0.55, pan)


def fft_convolve(x: np.ndarray, h: np.ndarray) -> np.ndarray:
    n = 1
    need = len(x) + len(h) - 1
    while n < need:
        n <<= 1
    y = np.fft.irfft(np.fft.rfft(x, n) * np.fft.rfft(h, n), n)
    return y[:need]


def add_hall(L: np.ndarray, R: np.ndarray, wet: float = 0.24, t60: float = 1.9, predelay: float = 0.02, seed: int = 7):
    rng = np.random.default_rng(seed)
    n_ir = int(SR * t60 * 1.08)
    t = np.arange(n_ir) / SR
    env = np.exp(-6.9078 * t / t60)
    pre = int(predelay * SR)
    env[:pre] = 0.0
    irs = []
    for _ in range(2):
        h = rng.standard_normal(n_ir)
        # 简易高频滚降 + 去除超低频隆隆声
        h = np.convolve(h, np.ones(7) / 7.0, mode="same")
        h -= np.convolve(h, np.ones(180) / 180.0, mode="same")
        h *= env
        h /= math.sqrt(float(np.sum(h * h)) + 1e-12)
        irs.append(h)
    wetL = fft_convolve(L, irs[0])
    wetR = fft_convolve(R, irs[1])
    out_n = max(len(wetL), len(wetR))
    outL = np.zeros(out_n)
    outR = np.zeros(out_n)
    outL[: len(L)] += L
    outR[: len(R)] += R
    outL[: len(wetL)] += wet * wetL
    outR[: len(wetR)] += wet * wetR
    return outL, outR


def master(L: np.ndarray, R: np.ndarray, fade_in: float = 0.6, fade_out: float = 2.2) -> tuple[np.ndarray, np.ndarray]:
    peak = max(float(np.max(np.abs(L))), float(np.max(np.abs(R))), 1e-9)
    # 软限幅前留出余量
    target = 0.90
    L = L / peak * target
    R = R / peak * target
    L = np.tanh(L * 1.08) / math.tanh(1.08)
    R = np.tanh(R * 1.08) / math.tanh(1.08)
    peak2 = max(float(np.max(np.abs(L))), float(np.max(np.abs(R))), 1e-9)
    L *= 0.92 / peak2
    R *= 0.92 / peak2
    n = len(L)
    fi = int(fade_in * SR)
    fo = int(fade_out * SR)
    env = np.ones(n)
    env[:fi] = np.linspace(0, 1, fi) ** 1.2
    env[-fo:] = np.linspace(1, 0, fo) ** 1.3
    return L * env, R * env


def write_wav(path: Path, L: np.ndarray, R: np.ndarray) -> None:
    data = np.empty(len(L) * 2, dtype=np.int16)
    data[0::2] = np.clip(L * 32767.0, -32768, 32767).astype(np.int16)
    data[1::2] = np.clip(R * 32767.0, -32768, 32767).astype(np.int16)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(data.tobytes())


# ----------------------------------------------------------------------------
# 曲目 1：Jingle Bells（C 大调，4/4）
# ----------------------------------------------------------------------------

def chord_jb(name: str):
    table = {
        "C": (36, [55, 60, 64, 67], [60, 64, 67, 72, 67, 64, 67, 64]),
        "F": (41, [53, 57, 60, 65], [57, 60, 65, 69, 65, 60, 65, 60]),
        "G7": (43, [55, 59, 62, 65], [55, 59, 62, 67, 62, 59, 62, 59]),
    }
    return table[name]


JB_BARS = [
    [("E4", 0, 1), ("E4", 1, 1), ("E4", 2, 1)],
    [("E4", 0, 1), ("E4", 1, 1), ("E4", 2, 1)],
    [("E4", 0, 1), ("G4", 1, 1), ("C5", 2, 1), ("D5", 3, 1)],
    [("E4", 0, 3.6)],
    [("F4", 0, 1), ("F4", 1, 1), ("F4", 2, 1), ("F4", 3, 1)],
    [("F4", 0, 1), ("E4", 1, 1), ("E4", 2, 1), ("E4", 3, 1)],
    [("E4", 0, 1), ("D4", 1, 1), ("D4", 2, 1), ("E4", 3, 1)],
    [("D4", 0, 2.8), ("G4", 3, 1)],
    [("E4", 0, 1), ("E4", 1, 1), ("E4", 2, 1)],
    [("E4", 0, 1), ("E4", 1, 1), ("E4", 2, 1)],
    [("E4", 0, 1), ("G4", 1, 1), ("C5", 2, 1), ("D5", 3, 1)],
    [("E4", 0, 3.6)],
    [("F4", 0, 1), ("F4", 1, 1), ("F4", 2, 1), ("F4", 3, 1)],
    [("F4", 0, 1), ("E4", 1, 1), ("E4", 2, 1), ("E4", 3, 1)],
    [("G4", 0, 1), ("G4", 1, 1), ("F4", 2, 1), ("D4", 3, 1)],
    [("C4", 0, 3.6)],
]
JB_CHORDS = ["C", "C", "C", "C", "F", "F", "G7", "G7", "C", "C", "C", "C", "F", "F", "G7", "C"]
SLEIGH_44 = [0.62, 0.22, 0.40, 0.24, 0.68, 0.22, 0.40, 0.26]


def add_bar_44(mx: Mix, start: float, chord_name: str, *, pad_gain: float, arp_gain: float,
               arp_step: float, bass_gain: float, sleigh_gain: float, strings_gain: float = 0.0,
               bass_split: bool = False, beats: float = 4.0, full_arp: bool = True) -> None:
    bass_root, pad_notes, arp_notes = chord_jb(chord_name)
    for m in pad_notes:
        mx.add_note("pad", start, m, beats, pad_gain, pan=(-0.25 if m % 2 else 0.25))
        if strings_gain > 0:
            mx.add_note("strings", start, m + 12, beats, strings_gain, pan=(0.3 if m % 2 else -0.3))
    if full_arp:
        for i in range(int(beats / arp_step)):
            b = start + i * arp_step
            pan = -0.28 if i % 2 == 0 else 0.28
            mx.add_note("pluck", b, arp_notes[i % len(arp_notes)], arp_step * 1.4, arp_gain * (1.0 if i % 4 == 0 else 0.82), pan)
    if bass_split:
        mx.add_note("bass", start, bass_root, beats * 0.48, bass_gain)
        mx.add_note("bass", start + beats * 0.5, bass_root + 12, beats * 0.42, bass_gain * 0.78)
    else:
        mx.add_note("bass", start, bass_root, beats * 0.94, bass_gain)
    if sleigh_gain > 0:
        for i in range(int(beats * 2)):
            mx.sleigh(start + i * 0.5, SLEIGH_44[i % 8] * sleigh_gain, pan=(-0.22 if i % 2 else 0.22))


def build_jingle_bells() -> tuple[np.ndarray, np.ndarray]:
    bpm = 132
    bars = 4 + 16 * 3 + 4
    total_beats = bars * 4
    mx = Mix(bpm, total_beats, tail=4.5)

    def section(start: float, chords, melody_kind: str, *, mel_gain: float, glock_gain: float,
                pad_gain: float, arp_gain: float, bass_gain: float, sleigh_gain: float,
                strings_gain: float = 0.0, lead_bars: bool = True, bass_split: bool = False) -> None:
        for i, chord in enumerate(chords):
            b = start + i * 4
            add_bar_44(mx, b, chord, pad_gain=pad_gain, arp_gain=arp_gain, arp_step=0.5,
                       bass_gain=bass_gain, sleigh_gain=sleigh_gain, strings_gain=strings_gain,
                       bass_split=bass_split)
            if lead_bars:
                for name, off, dur in JB_BARS[i]:
                    mx.add_note(melody_kind, b + off, n2m(name), dur, mel_gain, pan=-0.06)
                    if glock_gain > 0:
                        mx.add_note("glock", b + off, n2m(name) + 12, dur, glock_gain, pan=0.24)

    # 前奏 4 小节
    intro_chords = ["C", "F", "C", "G7"]
    for i, chord in enumerate(intro_chords):
        b = i * 4
        add_bar_44(mx, b, chord, pad_gain=0.9, arp_gain=0.85, arp_step=0.5, bass_gain=0.85,
                   sleigh_gain=0.55, bass_split=False)
    # 前奏的小铃声点缀
    for name, off in [("C5", 0.0), ("E5", 0.5), ("G5", 1.0), ("C5", 2.0)]:
        mx.add_note("glock", off, n2m(name), 0.5, 0.55, pan=0.15)
    for name, off in [("G5", 0.0), ("E5", 1.0), ("D5", 2.0), ("G4", 3.0)]:
        mx.add_note("glock", 12 + off, n2m(name), 0.5, 0.45, pan=-0.15)

    cursor = 16.0
    # 主歌 A
    section(cursor, JB_CHORDS, "celesta", mel_gain=0.95, glock_gain=0.0, pad_gain=1.0, arp_gain=0.95,
            bass_gain=0.92, sleigh_gain=0.82, strings_gain=0.0, bass_split=False)
    cursor += 64.0
    # 副歌 B（加入钟琴与弦乐）
    section(cursor, JB_CHORDS, "celesta", mel_gain=1.0, glock_gain=0.42, pad_gain=1.12, arp_gain=1.05,
            bass_gain=1.0, sleigh_gain=1.0, strings_gain=0.5, bass_split=True)
    cursor += 64.0
    # 副歌 B'（全员）
    section(cursor, JB_CHORDS, "celesta", mel_gain=1.02, glock_gain=0.55, pad_gain=1.2, arp_gain=1.12,
            bass_gain=1.05, sleigh_gain=1.08, strings_gain=0.72, bass_split=True)
    cursor += 64.0

    # 尾声 4 小节
    outro_chords = ["C", "F", "G7", "C"]
    for i, chord in enumerate(outro_chords):
        b = cursor + i * 4
        add_bar_44(mx, b, chord, pad_gain=1.0, arp_gain=0.85, arp_step=0.5, bass_gain=0.9,
                   sleigh_gain=0.5 if i < 3 else 0.25, bass_split=False)
    fin = cursor + 12.0
    for j, name in enumerate(["C4", "E4", "G4", "C5", "E5"]):
        mx.add_note("celesta", fin + j * 0.08, n2m(name), 3.0, 0.8 - j * 0.06, pan=-0.1 + j * 0.05)
    mx.add_note("glock", fin + 0.05, n2m("C6"), 3.0, 0.55, pan=0.18)
    mx.add_note("glock", fin + 0.35, n2m("G5"), 3.0, 0.45, pan=-0.18)
    mx.add_note("bass", fin, n2m("C2"), 3.2, 0.9)

    L, R = add_hall(mx.L, mx.R, wet=0.22, t60=1.7, seed=101)
    return master(L, R, fade_in=0.5, fade_out=2.4)


# ----------------------------------------------------------------------------
# 曲目 2：Silent Night（C 大调，6/8 压缩小节，每小节 3 拍）
# ----------------------------------------------------------------------------

SN_CHORDS = ["C", "C", "G7", "C", "F", "C", "F", "C", "G7", "C", "G7", "C"]
SN_BARS = [
    [("G4", 1.5), ("A4", 0.5), ("G4", 1.0), ("E4", 3.0)],
    [("G4", 1.5), ("A4", 0.5), ("G4", 1.0), ("E4", 3.0)],
    [("D5", 2.0), ("D5", 1.0), ("B4", 3.0)],
    [("C5", 2.0), ("C5", 1.0), ("G4", 3.0)],
    [("A4", 2.0), ("A4", 1.0), ("C5", 1.5), ("B4", 0.5), ("A4", 1.0)],
    [("G4", 1.5), ("A4", 0.5), ("G4", 1.0), ("E4", 3.0)],
    [("A4", 2.0), ("A4", 1.0), ("C5", 1.5), ("B4", 0.5), ("A4", 1.0)],
    [("G4", 1.5), ("A4", 0.5), ("G4", 1.0), ("E4", 3.0)],
    [("D5", 2.0), ("D5", 1.0), ("F5", 1.5), ("D5", 0.5), ("B4", 1.0)],
    [("C5", 3.0), ("E5", 3.0)],
    [("C5", 1.0), ("G4", 1.0), ("E4", 1.0), ("G4", 1.5), ("F4", 0.5), ("D4", 1.0)],
    [("C5", 3.0)],
]


def chord_sn(name: str):
    table = {
        "C": (36, [48, 55, 60, 64], [55, 60, 64, 67, 72, 67]),
        "F": (41, [53, 57, 60, 65], [53, 60, 65, 69, 72, 69]),
        "G7": (43, [55, 59, 62, 65], [55, 62, 65, 71, 74, 71]),
    }
    return table[name]


def sn_bar(mx: Mix, start: float, chord_name: str, *, pad_gain: float, arp_gain: float, bass_gain: float,
           strings_gain: float = 0.0, bass_fifth: bool = False) -> None:
    root, pad_notes, arp_notes = chord_sn(chord_name)
    for j, m in enumerate(pad_notes):
        mx.add_note("pad", start, m, 2.92, pad_gain, pan=(-0.22 if j % 2 else 0.22))
        if strings_gain > 0 and j >= 2:
            mx.add_note("strings", start, m + 12, 2.92, strings_gain, pan=(0.26 if j % 2 else -0.26))
    for i, m in enumerate(arp_notes):
        b = start + i * 0.5
        pan = -0.3 if i % 2 == 0 else 0.3
        mx.add_note("pluck", b, m, 1.25, arp_gain * (1.0 if i == 0 else 0.82), pan)
    mx.add_note("bass", start, root, 2.35 if bass_fifth else 2.92, bass_gain)
    if bass_fifth:
        mx.add_note("bass", start + 1.5, root + 7, 1.35, bass_gain * 0.65)


def sn_section(mx: Mix, start: float, melody_kind: str, *, mel_gain: float, harmony_kind: str | None,
               harm_gain: float, pad_gain: float, arp_gain: float, bass_gain: float,
               strings_gain: float = 0.0, bass_fifth: bool = False) -> None:
    for bi, chord in enumerate(SN_CHORDS):
        b = start + bi * 3.0
        sn_bar(mx, b, chord, pad_gain=pad_gain, arp_gain=arp_gain, bass_gain=bass_gain,
               strings_gain=strings_gain, bass_fifth=bass_fifth)
        cursor = 0.0
        for name, eighths in SN_BARS[bi]:
            dur = eighths * 0.5
            mx.add_note(melody_kind, b + cursor, n2m(name), dur, mel_gain, pan=-0.04)
            if harmony_kind:
                # 只在时值较长的旋律音上叠加高声部，避免过密
                mx.add_note(harmony_kind, b + cursor, n2m(name) + 12, dur, harm_gain, pan=0.2)
            cursor += dur


def build_silent_night() -> tuple[np.ndarray, np.ndarray]:
    bpm = 84
    bars = 2 + 12 * 3 + 2
    total_beats = bars * 3
    mx = Mix(bpm, total_beats, tail=5.0)

    # 前奏 2 小节
    for bi, chord in enumerate(["C", "G7"]):
        sn_bar(mx, bi * 3.0, chord, pad_gain=0.95, arp_gain=0.9, bass_gain=0.8)
    for j, name in enumerate(["G5", "E5", "C5"]):
        mx.add_note("glock", 3.0 + j * 0.5, n2m(name), 1.0, 0.34, pan=(-0.2 if j % 2 else 0.2))

    cursor = 6.0
    # 第一段：八音盒独奏
    sn_section(mx, cursor, "musicbox", mel_gain=1.08, harmony_kind=None, harm_gain=0.0,
               pad_gain=0.95, arp_gain=0.86, bass_gain=0.82, strings_gain=0.0)
    cursor += 36.0
    # 第二段：钢片琴 + 高八度八音盒微光
    sn_section(mx, cursor, "celesta", mel_gain=0.98, harmony_kind="musicbox", harm_gain=0.36,
               pad_gain=1.08, arp_gain=1.02, bass_gain=1.0, strings_gain=0.32, bass_fifth=True)
    cursor += 36.0
    # 第三段：钟琴与弦乐渐起
    sn_section(mx, cursor, "celesta", mel_gain=1.0, harmony_kind="glock", harm_gain=0.46,
               pad_gain=1.18, arp_gain=1.08, bass_gain=1.06, strings_gain=0.55, bass_fifth=True)
    cursor += 36.0

    # 尾声 2 小节
    for bi in range(2):
        sn_bar(mx, cursor + bi * 3.0, "C", pad_gain=1.0 if bi == 0 else 0.8, arp_gain=0.75,
               bass_gain=0.82, strings_gain=0.3, bass_fifth=False)
    fin = cursor + 3.0
    for j, name in enumerate(["C5", "E5", "G5", "C6"]):
        mx.add_note("musicbox", fin + j * 0.36, n2m(name), 1.2, 0.62 - j * 0.05, pan=-0.16 + j * 0.1)
    mx.add_note("glock", fin + 0.2, n2m("G5"), 2.0, 0.42, pan=0.12)

    L, R = add_hall(mx.L, mx.R, wet=0.27, t60=2.3, seed=202)
    return master(L, R, fade_in=0.7, fade_out=2.6)


# ----------------------------------------------------------------------------
# 曲目 3：Deck the Halls（F 大调，4/4）
# ----------------------------------------------------------------------------

def chord_dh(name: str):
    table = {
        "F": (41, [53, 57, 60, 65], [57, 60, 65, 69, 72, 69, 65, 60]),
        "C7": (36, [52, 55, 58, 64], [55, 60, 64, 67, 72, 67, 64, 60]),
        "G7": (43, [55, 59, 62, 65], [55, 59, 62, 67, 71, 67, 62, 59]),
        "Dm": (38, [50, 53, 57, 62], [57, 62, 65, 69, 74, 69, 65, 62]),
        "Bb": (46, [53, 58, 62, 65], [58, 62, 65, 70, 74, 70, 65, 62]),
    }
    return table[name]


DH_L1 = [
    ("C5", 0, 1.5), ("Bb4", 1.5, 0.5), ("A4", 2, 1), ("G4", 3, 1),
    ("F4", 4, 1), ("G4", 5, 1), ("A4", 6, 1), ("F4", 7, 1),
    ("G4", 8, 1), ("A4", 9, 0.5), ("Bb4", 9.5, 0.5), ("G4", 10, 1), ("A4", 11, 1.5), ("G4", 12.5, 0.5),
    ("F4", 13, 1), ("E4", 14, 1), ("F4", 15, 2),
]
DH_L3 = [
    ("G4", 0, 1.5), ("A4", 1.5, 0.5), ("B4", 2, 1), ("G4", 3, 1),
    ("A4", 4, 1.5), ("B4", 5.5, 0.5), ("C5", 6, 1), ("G4", 7, 1),
    ("A4", 8, 0.5), ("B4", 8.5, 0.5), ("C5", 9, 1), ("D5", 10, 0.5), ("E5", 10.5, 0.5), ("F5", 11, 1),
    ("E5", 12, 1), ("D5", 13, 1), ("C5", 14, 2),
]
DH_L4 = [
    ("C5", 0, 1.5), ("Bb4", 1.5, 0.5), ("A4", 2, 1), ("G4", 3, 1),
    ("F4", 4, 1), ("G4", 5, 1), ("A4", 6, 1), ("F4", 7, 1),
    ("D5", 8, 0.5), ("D5", 8.5, 0.5), ("D5", 9, 0.5), ("D5", 9.5, 0.5), ("C5", 10, 1.5), ("Bb4", 11.5, 0.5),
    ("A4", 12, 1), ("G4", 13, 1), ("F4", 14, 2),
]
DH_A_CHORDS = ["F", "F", "C7", "F", "F", "F", "C7", "F", "G7", "F", "Dm", "C7", "F", "Dm", "Bb:C7", "F"]
DH_B_CHORDS = ["F", "F", "C7", "F", "F", "Dm", "Bb:C7", "F"]
DH_A_MELODY = DH_L1 + DH_L1 + DH_L3 + DH_L4
DH_B_MELODY = DH_L1 + DH_L4


def dh_bar(mx: Mix, start: float, chord_name: str, *, pad_gain: float, arp_gain: float, bass_gain: float,
           sleigh_gain: float, strings_gain: float = 0.0) -> None:
    parts = chord_name.split(":") if ":" in chord_name else [chord_name]
    step = 4.0 / len(parts)
    for pi, part in enumerate(parts):
        b = start + pi * step
        root, pad_notes, arp_notes = chord_dh(part)
        for j, m in enumerate(pad_notes):
            mx.add_note("pad", b, m, step * 0.96, pad_gain, pan=(-0.25 if j % 2 else 0.25))
            if strings_gain > 0 and j >= 2:
                mx.add_note("strings", b, m + 12, step * 0.96, strings_gain, pan=(0.28 if j % 2 else -0.28))
        arp_count = int(step * 2)
        for i in range(arp_count):
            m = arp_notes[(pi * 4 + i) % len(arp_notes)]
            bb = b + i * 0.5
            pan = -0.3 if (i + pi) % 2 == 0 else 0.3
            mx.add_note("pluck", bb, m, 0.62, arp_gain * (1.0 if i % 4 == 0 else 0.82), pan)
        gf = 0.62 if part == "Bb" else 1.0
        mx.add_note("bass", b, root, step * 0.48 if len(parts) > 1 else step * 0.47, bass_gain * gf)
        mx.add_note("bass", b + step * 0.5, root + (12 if len(parts) > 1 else 7), step * 0.44, bass_gain * 0.74 * gf)
    for i in range(8):
        mx.sleigh(start + i * 0.5, SLEIGH_44[i] * sleigh_gain, pan=(-0.24 if i % 2 else 0.24))


def dh_section(mx: Mix, start: float, chords, melody, *, melody_kind: str, mel_gain: float, glock_gain: float,
               pad_gain: float, arp_gain: float, bass_gain: float, sleigh_gain: float, strings_gain: float = 0.0,
               play_melody: bool = True) -> None:
    for i, chord in enumerate(chords):
        b = start + i * 4
        dh_bar(mx, b, chord, pad_gain=pad_gain, arp_gain=arp_gain, bass_gain=bass_gain,
               sleigh_gain=sleigh_gain, strings_gain=strings_gain)
    if play_melody:
        for name, off, dur in melody:
            mx.add_note(melody_kind, start + off, n2m(name), dur, mel_gain, pan=-0.04)
            if glock_gain > 0:
                mx.add_note("glock", start + off, n2m(name) + 12, dur, glock_gain, pan=0.24)


def build_deck_the_halls() -> tuple[np.ndarray, np.ndarray]:
    bpm = 112
    bars = 2 + 16 + 8 + 16 + 2
    total_beats = bars * 4
    mx = Mix(bpm, total_beats, tail=4.5)

    # 前奏 2 小节
    for i, chord in enumerate(["F", "C7"]):
        dh_bar(mx, i * 4.0, chord, pad_gain=0.9, arp_gain=0.9, bass_gain=0.82, sleigh_gain=0.55)
    for name, off in [("C5", 0.0), ("A4", 1.0), ("F4", 2.0), ("A4", 3.0)]:
        mx.add_note("glock", off, n2m(name) + 12, 0.8, 0.38, pan=0.12)

    cursor = 8.0
    # A1
    dh_section(mx, cursor, DH_A_CHORDS, DH_A_MELODY, melody_kind="celesta", mel_gain=0.96, glock_gain=0.0,
               pad_gain=0.98, arp_gain=0.95, bass_gain=0.92, sleigh_gain=0.76)
    cursor += 64.0
    # B
    dh_section(mx, cursor, DH_B_CHORDS, DH_B_MELODY, melody_kind="celesta", mel_gain=1.0, glock_gain=0.40,
               pad_gain=1.1, arp_gain=1.04, bass_gain=1.0, sleigh_gain=0.92, strings_gain=0.36)
    cursor += 32.0
    # A2
    dh_section(mx, cursor, DH_A_CHORDS, DH_A_MELODY, melody_kind="celesta", mel_gain=1.02, glock_gain=0.50,
               pad_gain=1.16, arp_gain=1.08, bass_gain=1.04, sleigh_gain=1.0, strings_gain=0.55)
    cursor += 64.0

    # 尾声 2 小节
    dh_bar(mx, cursor, "F", pad_gain=1.0, arp_gain=0.85, bass_gain=0.9, sleigh_gain=0.5, strings_gain=0.3)
    for name, off, dur in [("C5", 0.0, 1.0), ("Bb4", 1.0, 1.0), ("A4", 2.0, 1.0), ("G4", 3.0, 1.0)]:
        mx.add_note("celesta", cursor + off, n2m(name), dur, 0.82, pan=-0.05)
    cursor += 4.0
    dh_bar(mx, cursor, "F", pad_gain=0.95, arp_gain=0.7, bass_gain=0.85, sleigh_gain=0.22, strings_gain=0.3)
    mx.add_note("celesta", cursor, n2m("F4"), 3.2, 0.9)
    mx.add_note("glock", cursor + 0.05, n2m("F5"), 3.0, 0.5, pan=0.15)
    mx.add_note("glock", cursor + 0.2, n2m("C6"), 3.0, 0.42, pan=-0.15)
    mx.add_note("bass", cursor, n2m("F2"), 3.4, 0.9)

    L, R = add_hall(mx.L, mx.R, wet=0.22, t60=1.8, seed=303)
    return master(L, R, fade_in=0.5, fade_out=2.4)


# ----------------------------------------------------------------------------
# 曲目 4：We Wish You a Merry Christmas（G 大调，3/4）
# ----------------------------------------------------------------------------

def chord_ww(name: str):
    table = {
        "G": (43, [55, 59, 62, 67], [55, 62, 67, 71, 74, 71]),
        "C": (36, [48, 55, 60, 64], [48, 55, 60, 64, 67, 64]),
        "A7": (45, [57, 61, 64, 67], [57, 61, 64, 67, 73, 67]),
        "D": (38, [50, 57, 62, 66], [50, 57, 62, 66, 69, 66]),
        "B7": (47, [54, 59, 63, 66], [54, 59, 63, 66, 71, 66]),
        "Em": (40, [52, 55, 59, 64], [52, 59, 64, 67, 71, 67]),
        "D7": (38, [54, 57, 60, 66], [54, 57, 60, 62, 66, 62]),
    }
    return table[name]


WW_A_CHORDS = ["G", "C", "A7", "D", "B7", "Em", "C:D7", "G"]
WW_B_CHORDS = ["G", "D", "C", "D", "D7", "G", "C:D7", "G"]
WW_A_MELODY = [
    ("D4", 0.0, 0.95),
    ("G4", 1.0, 0.95), ("G4", 2.0, 0.5), ("A4", 2.5, 0.5), ("G4", 3.0, 0.5), ("F#4", 3.5, 0.5),
    ("E4", 4.0, 1.0), ("E4", 5.0, 1.0), ("E4", 6.0, 1.0),
    ("A4", 7.0, 1.0), ("A4", 8.0, 0.5), ("B4", 8.5, 0.5), ("A4", 9.0, 0.5), ("G4", 9.5, 0.5),
    ("F#4", 10.0, 1.0), ("D4", 11.0, 1.0), ("D4", 12.0, 1.0),
    ("B4", 13.0, 1.0), ("B4", 14.0, 0.5), ("C5", 14.5, 0.5), ("B4", 15.0, 0.5), ("A4", 15.5, 0.5),
    ("G4", 16.0, 1.0), ("E4", 17.0, 1.0), ("E4", 18.0, 0.5), ("E4", 18.5, 0.5),
    ("E4", 19.0, 1.0), ("A4", 20.0, 1.0), ("F#4", 21.0, 1.0),
    ("G4", 22.0, 2.0),
]
WW_B_MELODY = [
    ("D4", 0.0, 0.95),
    ("G4", 1.0, 1.0), ("G4", 2.0, 1.0), ("G4", 3.0, 1.0),
    ("F#4", 4.0, 2.0), ("F#4", 6.0, 1.0),
    ("G4", 7.0, 1.0), ("F#4", 8.0, 1.0), ("E4", 9.0, 1.0),
    ("D4", 10.0, 2.0), ("B4", 12.0, 1.0),
    ("C5", 13.0, 1.0), ("B4", 14.0, 1.0), ("A4", 15.0, 1.0),
    ("D5", 16.0, 1.0), ("D4", 17.0, 1.0), ("D4", 18.0, 0.5), ("D4", 18.5, 0.5),
    ("E4", 19.0, 1.0), ("A4", 20.0, 1.0), ("F#4", 21.0, 1.0),
    ("G4", 22.0, 2.0),
]
SLEIGH_34 = [0.60, 0.20, 0.40, 0.22, 0.46, 0.24]


def ww_bar(mx: Mix, start_beat: float, chord_name: str, *, pad_gain: float, arp_gain: float, bass_gain: float,
           sleigh_gain: float, strings_gain: float = 0.0) -> None:
    parts = chord_name.split(":") if ":" in chord_name else [chord_name]
    step = 3.0 / len(parts)
    for pi, part in enumerate(parts):
        b = start_beat + pi * step
        root, pad_notes, arp_notes = chord_ww(part)
        for j, m in enumerate(pad_notes):
            mx.add_note("pad", b, m, step * 0.97, pad_gain, pan=(-0.24 if j % 2 else 0.24))
            if strings_gain > 0 and j >= 2:
                mx.add_note("strings", b, m + 12, step * 0.97, strings_gain, pan=(0.26 if j % 2 else -0.26))
        if len(parts) > 1:
            # 两拍 C + 一拍 D7：分解和弦按各和弦时值切分
            n_arp = 4 if pi == 0 else 2
            arp_list = arp_notes[:n_arp] if pi == 0 else [arp_notes[2], arp_notes[4]]
        else:
            n_arp = int(round(step * 2))
            arp_list = arp_notes[:n_arp]
        for i in range(n_arp):
            m = arp_list[i % len(arp_list)]
            bb = b + i * 0.5
            pan = -0.3 if (i + pi) % 2 == 0 else 0.3
            mx.add_note("pluck", bb, m, 0.62, arp_gain * (1.0 if i == 0 else 0.82), pan)
        if len(parts) > 1:
            mx.add_note("bass", b, root, step * 0.92, bass_gain)
        else:
            mx.add_note("bass", b, root, step * 0.46, bass_gain)
            mx.add_note("bass", b + step * 0.5, root + 7, step * 0.42, bass_gain * 0.72)
    for i in range(6):
        mx.sleigh(start_beat + i * 0.5, SLEIGH_34[i] * sleigh_gain, pan=(-0.22 if i % 2 else 0.22))


def ww_section(mx: Mix, start: float, chords, melody, *, melody_kind: str, mel_gain: float, glock_gain: float,
               pad_gain: float, arp_gain: float, bass_gain: float, sleigh_gain: float, strings_gain: float = 0.0,
               harmony_kind: str | None = None, harm_gain: float = 0.0) -> None:
    for i, chord in enumerate(chords):
        ww_bar(mx, start + 1.0 + i * 3.0, chord, pad_gain=pad_gain, arp_gain=arp_gain, bass_gain=bass_gain,
               sleigh_gain=sleigh_gain, strings_gain=strings_gain)
    for name, off, dur in melody:
        mx.add_note(melody_kind, start + off, n2m(name), dur, mel_gain, pan=-0.04)
        if glock_gain > 0:
            mx.add_note("glock", start + off, n2m(name) + 12, dur, glock_gain, pan=0.24)
        if harmony_kind:
            mx.add_note(harmony_kind, start + off, n2m(name) + 12, dur, harm_gain, pan=0.18)


def build_we_wish() -> tuple[np.ndarray, np.ndarray]:
    bpm = 118
    total_beats = 6 + 24 * 5 + 4
    mx = Mix(bpm, total_beats, tail=4.8)

    # 前奏 2 小节：G | D7
    for i, chord in enumerate(["G", "D7"]):
        ww_bar(mx, i * 3.0, chord, pad_gain=0.9, arp_gain=0.9, bass_gain=0.82, sleigh_gain=0.55)
    for j, name in enumerate(["D5", "G5", "B5", "G5"]):
        mx.add_note("glock", j * 0.75, n2m(name), 0.8, 0.34, pan=(-0.2 if j % 2 else 0.2))

    cursor = 6.0
    # A1
    ww_section(mx, cursor, WW_A_CHORDS, WW_A_MELODY, melody_kind="celesta", mel_gain=0.98, glock_gain=0.34,
               pad_gain=0.98, arp_gain=0.94, bass_gain=0.92, sleigh_gain=0.8)
    cursor += 24.0
    # B1
    ww_section(mx, cursor, WW_B_CHORDS, WW_B_MELODY, melody_kind="musicbox", mel_gain=1.06, glock_gain=0.28,
               pad_gain=1.04, arp_gain=0.98, bass_gain=0.96, sleigh_gain=0.88, strings_gain=0.28)
    cursor += 24.0
    # A2
    ww_section(mx, cursor, WW_A_CHORDS, WW_A_MELODY, melody_kind="celesta", mel_gain=1.0, glock_gain=0.44,
               pad_gain=1.12, arp_gain=1.04, bass_gain=1.0, sleigh_gain=0.98, strings_gain=0.45,
               harmony_kind="strings", harm_gain=0.0)
    cursor += 24.0
    # B2
    ww_section(mx, cursor, WW_B_CHORDS, WW_B_MELODY, melody_kind="celesta", mel_gain=1.0, glock_gain=0.46,
               pad_gain=1.16, arp_gain=1.08, bass_gain=1.04, sleigh_gain=1.04, strings_gain=0.55,
               harmony_kind="musicbox", harm_gain=0.40)
    cursor += 24.0
    # A3 终段
    ww_section(mx, cursor, WW_A_CHORDS, WW_A_MELODY, melody_kind="celesta", mel_gain=1.02, glock_gain=0.64,
               pad_gain=1.2, arp_gain=1.1, bass_gain=1.06, sleigh_gain=1.08, strings_gain=0.65)
    cursor += 24.0

    # 终止和弦（4 拍）
    ww_bar(mx, cursor, "G", pad_gain=0.95, arp_gain=0.65, bass_gain=0.86, sleigh_gain=0.18, strings_gain=0.4)
    for j, name in enumerate(["G4", "B4", "D5", "G5"]):
        mx.add_note("celesta", cursor + j * 0.07, n2m(name), 2.4, 0.78 - j * 0.05)
    mx.add_note("glock", cursor + 0.1, n2m("G5"), 2.4, 0.46, pan=0.16)
    mx.add_note("glock", cursor + 0.32, n2m("D6"), 2.4, 0.34, pan=-0.16)
    mx.add_note("bass", cursor, n2m("G2"), 2.8, 0.9)

    L, R = add_hall(mx.L, mx.R, wet=0.23, t60=1.9, seed=404)
    return master(L, R, fade_in=0.5, fade_out=2.4)


# ----------------------------------------------------------------------------
# 导出
# ----------------------------------------------------------------------------

def encode_mp3(ffmpeg: str, wav_path: Path, mp3_path: Path, title: str) -> None:
    cmd = [
        ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(wav_path),
        "-codec:a", "libmp3lame", "-b:a", "160k", "-ar", str(SR),
        "-metadata", f"title={title}", "-metadata", "artist=圣诞雪夜 · 原创合成编曲",
        "-metadata", "album=Christmas Snow", str(mp3_path),
    ]
    subprocess.run(cmd, check=True, capture_output=True, text=True)


def main() -> int:
    try:
        import imageio_ffmpeg
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:
        ffmpeg = shutil.which("ffmpeg") or ""
    if not ffmpeg or not Path(ffmpeg).exists():
        print("未找到 ffmpeg，无法编码 MP3。请安装 imageio-ffmpeg 或系统 ffmpeg。", file=sys.stderr)
        return 1
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    builders = [
        ("01_jingle_bells.mp3", "Jingle Bells · 铃儿响叮当", "轻快雪橇版", build_jingle_bells),
        ("02_silent_night.mp3", "Silent Night · 平安夜", "八音盒摇篮版", build_silent_night),
        ("03_deck_the_halls.mp3", "Deck the Halls · 装饰大厅", "竖琴欢颂版", build_deck_the_halls),
        ("04_we_wish_you.mp3", "We Wish You a Merry Christmas", "钟琴祝福版", build_we_wish),
    ]
    manifest = {"tracks": []}
    with tempfile.TemporaryDirectory(prefix="xmas_music_") as td:
        for filename, title, mood, builder in builders:
            print(f"[music] 正在合成：{title} ...", flush=True)
            L, R = builder()
            wav_path = Path(td) / (Path(filename).stem + ".wav")
            write_wav(wav_path, L, R)
            mp3_path = OUT_DIR / filename
            encode_mp3(ffmpeg, wav_path, mp3_path, title)
            dur = len(L) / SR
            size_mb = mp3_path.stat().st_size / 1024 / 1024
            print(f"        -> {filename}  {dur:5.1f}s  {size_mb:.2f} MB", flush=True)
            manifest["tracks"].append({"file": filename, "title": title, "mood": mood, "duration": round(dur, 2)})
    (OUT_DIR / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[music] 完成，共 {len(builders)} 首，输出目录：{OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
