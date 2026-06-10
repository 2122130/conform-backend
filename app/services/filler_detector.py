"""
Whisperの文字起こし結果からフィラーワードを検出する。
フィラーワード = あー・えー・えっと・まあ・なんか・あの等
"""
from __future__ import annotations

import re
from pathlib import Path

from app.services.auto_cut import transcribe_segments

# 日本語フィラーワードのパターン
FILLER_PATTERNS = [
    r"^あ[ーあ]*$",
    r"^え[ーえ]*$",
    r"^えっと",
    r"^えーと",
    r"^まあ+$",
    r"^なんか$",
    r"^あの+$",
    r"^その+$",
    r"^うーん*$",
    r"^んー*$",
    r"^ちょっと$",
]


def is_filler(text: str) -> bool:
    t = text.strip().lower()
    for pattern in FILLER_PATTERNS:
        if re.match(pattern, t):
            return True
    # 1〜2文字で記号なし = フィラー候補
    if len(t) <= 2 and re.match(r"^[ぁ-ん]+$", t):
        return True
    return False


def detect_fillers(input_path: Path) -> dict:
    """
    動画を文字起こしし、フィラーワードを検出して返す。
    戻り値:
    {
      "transcript": [...全セグメント],
      "fillers": [
        {"id": 0, "start": 1.2, "end": 1.6, "text": "えー", "selected": true},
        ...
      ],
      "total_filler_duration": 12.4  # 削除可能な秒数合計
    }
    """
    segments = transcribe_segments(input_path)

    fillers = []
    filler_id = 0
    total_duration = 0.0

    for seg in segments:
        if is_filler(seg["text"]):
            duration = seg["end"] - seg["start"]
            fillers.append(
                {
                    "id": filler_id,
                    "start": round(seg["start"], 3),
                    "end": round(seg["end"], 3),
                    "text": seg["text"].strip(),
                    "duration": round(duration, 3),
                    "selected": True,
                }
            )
            total_duration += duration
            filler_id += 1

    return {
        "transcript": segments,
        "fillers": fillers,
        "total_filler_duration": round(total_duration, 2),
        "filler_count": len(fillers),
    }
