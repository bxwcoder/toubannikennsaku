#!/usr/bin/env python3
"""
第1段階：リール回転開始音を「録音から自動で見つける」実験

考え方
  ・リール回転開始時の音は、毎ゲームまったく同じデジタル音。
  ・ジャグラーは1ゲーム最低約4.1秒なので、その音は「4.1秒以上の間隔で何十回も、同じ波形で」現れる。
  ・そこで、録音の最初の部分から音の立ち上がりを候補として切り出し、
    録音全体で「同じ波形の音が4.1〜6秒間隔で何回現れるか」を調べ、一番多いものをお手本にする。
  ・見つかった同じ音を全部重ねて平均し、BGMなどの影響を減らしたお手本を作る。
  ・お手本を切り取らなくても、録音を1本渡すだけで登録できる可能性がある。

使い方:
  python3 auto_reel.py 録音.mp3 [--search 5 40] [--save お手本.wav]
"""
import argparse

import numpy as np
from scipy.signal import find_peaks, resample_poly, stft

from game_start_match import SR, load, match_curve


def candidates(y, r, a0, a1, n=40):
    f, t, Z = stft(y, fs=r, nperseg=256, noverlap=192)
    d = 20 * np.log10(np.abs(Z) + 1e-10)
    flux = np.maximum(np.diff(d, axis=1), 0).mean(0)
    tt = t[1:]
    i = (tt >= a0) & (tt <= a1)
    pk, _ = find_peaks(flux[i], distance=int(0.15 / (t[1] - t[0])))
    order = np.argsort(flux[i][pk])[::-1][:n]
    return tt[i][pk][order]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("audio")
    p.add_argument("--search", type=float, nargs=2, default=[5, 40], help="候補を探す範囲（秒）")
    p.add_argument("--len", type=float, default=0.8, help="お手本の長さ（秒）")
    p.add_argument("--th", type=float, default=None,
                   help="そっくり度のしきい値。省略時は録音ごとに自動で決める（一番大きな「すき間」）")
    p.add_argument("--save")
    a = p.parse_args()

    x = load(a.audio)
    # 候補探しは計算を軽くするため 1/4 の細かさで行う
    y = resample_poly(x, 1, 4)
    r = SR // 4
    L = int(0.5 * r)
    best = None
    for c in candidates(y, r, *a.search):
        s = match_curve(y, y[int(c * r):int(c * r) + L])
        pk, _ = find_peaks(s, height=0.7, distance=int(2.5 * r))
        if len(pk) < 5:
            continue
        iv = np.diff(pk) / r
        # 1ゲーム分の間隔（4.0〜6.0秒）で並んでいる割合
        game_like = np.mean((iv >= 4.0) & (iv <= 6.0))
        score = len(pk) * game_like
        if best is None or score > best[0]:
            best = (score, c, len(pk), np.median(iv), game_like)
    if best is None:
        print("繰り返し現れる音が見つかりませんでした")
        return
    _, c, n, med, gl = best
    print(f"お手本の候補: {c:.2f}秒の音（同じ音が{n}回、間隔の中央値{med:.2f}秒、"
          f"1ゲーム間隔の割合{gl * 100:.0f}%）")

    # 元の細かさで、少し前から切り出す
    start = max(0.0, c - 0.05)
    n_len = int(a.len * SR)
    tmpl = x[int(start * SR):int(start * SR) + n_len]
    # 見つかった同じ音を全部重ねて平均する → BGMなど毎回違う音が打ち消され、お手本がきれいになる
    for _ in range(3):
        s = match_curve(x, tmpl)
        pk, _ = find_peaks(s, height=0.45, distance=int(3.0 * SR))
        segs = [x[k:k + n_len] / (np.std(x[k:k + n_len]) + 1e-9) for k in pk if k + n_len < len(x)]
        tmpl = np.mean(segs, axis=0)
    print(f"お手本を{len(segs)}個の音の平均で作り直しました")
    s = match_curve(x, tmpl)
    pk, _ = find_peaks(s, height=0.1, distance=int(1.0 * SR))
    if a.th is None:
        # 山の高さを高い順に並べ、5番目以降で一番大きく落ちる所の真ん中をしきい値にする
        v = np.sort(s[pk])[::-1]
        drops = v[4:-1] - v[5:]
        i = int(np.argmax(drops)) + 4
        a.th = (v[i] + v[i + 1]) / 2
        print(f"しきい値を自動で決定: {a.th:.2f}（{v[i]:.2f} と {v[i + 1]:.2f} の間）")
    games, last = [], -1e9
    for k in pk:
        if s[k] >= a.th and (k - last) / SR >= 3.0:
            games.append(k)
            last = k
    others = [s[k] for k in pk if s[k] < a.th]
    print(f"ゲーム数: {len(games)}（そっくり度 最低{min(s[k] for k in games):.2f} / "
          f"数えなかった音の最高{max(others) if others else 0:.2f}）")
    if a.save:
        import soundfile as sf
        sf.write(a.save, tmpl / np.abs(tmpl).max() * 0.5, SR)
        print("お手本を保存:", a.save)


if __name__ == "__main__":
    main()
