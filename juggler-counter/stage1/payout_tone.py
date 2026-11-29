#!/usr/bin/env python3
"""
第1段階：払い出し音を「特徴的な音の高さ（周波数）」で見つける方法

発見：払い出し音には、いつも同じ高さの音が十数本同時に鳴っている
（3671, 5711, 9340, 11003, 11417, 11934, 14534, 15051Hz など）。
マイジャグラー5とマイジャグラー6で、この高さの組み合わせは同じだった。

方法：0.01秒ごとに「これらの高さが周りより何dB強いか」を計算し（強さ）、
強さが しきい値 を超えている時間の長さで ブドウ／チェリー を区別する。

使い方:
  python3 payout_tone.py 録音.mp3 [--th 11]
"""
import argparse
import subprocess

import numpy as np
from scipy.signal import stft

SR = 44100
LINES = [3671, 5711, 6287, 9340, 11003, 11417, 11531, 11934, 14534, 14674, 15051, 15573, 15730]


def load(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR),
                          "-f", "s16le", "-"], check=True, capture_output=True).stdout
    return np.frombuffer(raw, np.int16).astype(np.float64) / 32768


def tone_strength(x):
    f, t, Z = stft(x, fs=SR, nperseg=4096, noverlap=4096 - 441)
    d = 20 * np.log10(np.abs(Z) + 1e-10)
    rows = []
    for hz in LINES:
        i = np.argmin(abs(f - hz))
        line = d[i - 1:i + 2].max(0)
        neighbors = np.r_[i - 40:i - 6, i + 6:i + 40]
        rows.append(line - np.median(d[neighbors], axis=0))
    # 下から25%の値＝「ほぼ全部の高さが同時に強い」ときだけ大きくなる。
    # メダルを触る音は一部の高さだけ強いので、ここで小さくなる（MJ6の0:16で確認）
    s = np.percentile(np.array(rows), 25, axis=0)
    return t, np.convolve(s, np.ones(3) / 3, "same")


def find_runs(t, s, th, low_ratio=0.5, min_len=0.08):
    """強さが th を超えた場所を見つけ、th*low_ratio を下回るまでを1回の払い出しとする"""
    dt = t[1] - t[0]
    out, i = [], 0
    while i < len(s):
        if s[i] > th:
            a = i
            while a > 0 and s[a - 1] > th * low_ratio:
                a -= 1
            b, quiet = i, 0
            while b + 1 < len(s) and quiet < 6:
                b += 1
                quiet = quiet + 1 if s[b] < th * low_ratio else 0
            b -= quiet
            if (b - a + 1) * dt >= min_len:
                out.append((t[a], (b - a + 1) * dt, s[a:b + 1].max()))
            i = b + 1
        else:
            i += 1
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument("audio")
    p.add_argument("--th", type=float, default=11)
    p.add_argument("--grape-len", type=float, default=0.7)
    a = p.parse_args()
    t, s = tone_strength(load(a.audio))
    print(f"強さ: 全体の中央値 {np.median(s):.1f} / 99%点 {np.percentile(s, 99):.1f}")
    for st, ln, mx in find_runs(t, s, a.th):
        kind = "ブドウ候補" if ln >= a.grape_len else ("チェリー候補" if ln >= 0.2 else "短すぎ(不明)")
        print(f"  {st:7.2f}秒  長さ{ln:.2f}秒  強さ{mx:5.1f}  → {kind}")


if __name__ == "__main__":
    main()
