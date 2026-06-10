"""OpenAI Structured Outputs: natural language -> EditPlan JSON."""

from __future__ import annotations

import json
import re

from app.config import settings
from app.schemas.orchestrator import EditPlan, EditTask

SYSTEM_PROMPT = """あなたは動画編集AIです。ユーザーの日本語の指示を解析し、最適な編集タスクを選択してください。

You are the orchestrator for Conform, a video editing AI (like Cursor for video).
Convert the user's natural language into an ordered list of editing tasks.

Available task types:
- silence_cut: Remove silent parts. params: {} (optional threshold_db, min_silence_sec)
- text_cut: Cut segments matching spoken text. params: {"query": "phrase to match"}
- mosaic: Apply tracking mosaic. params: {"target": "face"|"person"|"all", "strength": 12-20}
- reverse: Reverse a timeline segment. params: {"start_sec": number, "end_sec": number}
- subtitle: Transcribe audio with Whisper and burn subtitles/テロップ into the video. params: {"language": "ja"|"en"}
- range_cut: start/end(秒)を指定して区間をカット ("24秒から26秒をカット" など). params: {"start": number, "end": number}
- speed_change: speed(倍率)で動画速度を変更 ("2倍速にして" "スロー再生" など). params: {"speed": number}
- volume_adjust: volume(0.0〜2.0)で音量を調整 ("音量を上げて" "ミュート" など). params: {"volume": number}
- color_grade: eq フィルタで明るさ・コントラスト・彩度を調整. params: {"brightness": number(-1〜1), "contrast": number(0〜2), "saturation": number(0〜3), "gamma": number(0.1〜10)}
- text_overlay: 任意テキストを任意位置に焼き込む. params: {"text": string, "position": "top-left"|"top-center"|"top-right"|"center"|"bottom-left"|"bottom-center"|"bottom-right", "font_size": number(20〜80), "color": "white"|"black"|"yellow"|"red", "start_time": number, "end_time": number(-1=最後まで)}
- crop: 動画をトリミング. params: {"preset": "16:9"|"9:16"|"1:1"|"4:3" (or empty), "x": number, "y": number, "width": number(-1=元の幅), "height": number(-1=元の高さ)}
- extract_audio: 動画から音声ファイル(MP3/WAV)を抽出. params: {"format": "mp3"|"wav"}
- remove_audio: 動画の音声トラックを削除して無音動画にする. params: {}
- add_bgm: 動画にBGMをミックス. params: {"bgm_file_id": string, "bgm_volume": number(0.0〜1.0)}
- filler_cut: 「あー」「えー」「えっと」などのフィラーワード(口癖)を自動検出して全削除する。params: {}
- trim: 動画を [start_sec, end_sec] の範囲に切り抜く（頭・尾のカット）。params: {"start_sec": number, "end_sec": number(-1=終端まで)}

Rules:
- Return tasks in logical execution order (e.g. silence_cut before mosaic if both requested).
- Use Japanese or English user intent faithfully.
- If user says 顔/face for mosaic, use target "face". Default mosaic target is "person".
- For reverse without times, use start_sec 0 and end_sec 3.
- Only include tasks the user asked for.
- Use filler_cut when user says "フィラーを消して", "えーあーを削除", "口癖を取り除いて" etc.
- Use trim when user says "頭の○秒をカット/削除", "冒頭○秒を消して", "最後の○秒を削除" etc. For "最初のN秒を削除" use start_sec=N, end_sec=-1. For "最後のN秒を削除" calculate end_sec=duration-N (set end_sec to a large number like 9999 if duration unknown, executor will clamp).
- Use range_cut for middle-section cuts like "10秒から20秒をカット". Use trim for head/tail trims."""

EDIT_PLAN_SCHEMA = {
    "type": "object",
    "properties": {
        "tasks": {
            "type": "array",
            "minItems": 1,
            "items": {
                "type": "object",
                "properties": {
                    "type": {
                        "type": "string",
                        "enum": ["silence_cut", "text_cut", "mosaic", "reverse", "subtitle", "range_cut", "speed_change", "volume_adjust", "color_grade", "text_overlay", "crop", "extract_audio", "remove_audio", "add_bgm", "filler_cut", "trim"],
                    },
                    "params": {"type": "object", "additionalProperties": True},
                },
                "required": ["type", "params"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["tasks"],
    "additionalProperties": False,
}


def _fallback_plan(user_prompt: str) -> EditPlan:
    """Rule-based planner when OPENAI_API_KEY is not set."""
    text = user_prompt.lower()
    tasks: list[EditTask] = []

    if re.search(r"無音|silence|静音", user_prompt, re.I):
        tasks.append(EditTask(type="silence_cut", params={}))

    if re.search(r"モザイク|mosaic|ぼかし|顔.*消|プライバシー", user_prompt, re.I):
        target = "face" if re.search(r"顔|face", user_prompt, re.I) else "person"
        tasks.append(EditTask(type="mosaic", params={"target": target, "strength": 14}))

    m = re.search(r"[「『](.+?)[」』]|セリフ[：:]\s*(.+)|query[：:]\s*(.+)", user_prompt)
    if re.search(r"テキスト|文字|セリフ|切り出", user_prompt) and m:
        q = next(g for g in m.groups() if g)
        tasks.append(EditTask(type="text_cut", params={"query": q.strip()}))

    if re.search(r"逆再生|reverse", user_prompt, re.I):
        tasks.append(EditTask(type="reverse", params={"start_sec": 0, "end_sec": 3}))

    if re.search(r"テロップ|字幕|テキスト入れ|キャプション|subtitle", user_prompt, re.I):
        lang = "en" if re.search(r"english|英語", user_prompt, re.I) else "ja"
        tasks.append(EditTask(type="subtitle", params={"language": lang}))

    head_cut_m = re.search(r"最初の?\s*(\d+(?:\.\d+)?)\s*秒", user_prompt)
    if head_cut_m and re.search(r"カット|削除|切", user_prompt):
        tasks.append(EditTask(
            type="range_cut",
            params={"start": 0.0, "end": float(head_cut_m.group(1))},
        ))

    range_pattern = r'(\d+(?:\.\d+)?)\s*秒?\s*[〜~から\-]\s*(\d+(?:\.\d+)?)\s*秒'
    if re.search(range_pattern, user_prompt) and any(k in user_prompt for k in ['カット', '削除', '切']):
        m2 = re.search(range_pattern, user_prompt)
        if m2:
            tasks.append(EditTask(
                type="range_cut",
                params={"start": float(m2.group(1)), "end": float(m2.group(2))},
            ))

    speed_pattern = r'(\d+(?:\.\d+)?)\s*倍速?|スロー|スロ[ーモ]|低速|高速|早回し'
    if re.search(speed_pattern, user_prompt, re.I):
        sm = re.search(r'(\d+(?:\.\d+)?)\s*倍速?', user_prompt)
        if sm:
            speed = float(sm.group(1))
        elif re.search(r'スロー|スロ[ーモ]|低速', user_prompt):
            speed = 0.5
        else:
            speed = 2.0
        tasks.append(EditTask(type="speed_change", params={"speed": speed}))

    if re.search(r'音量|ボリューム|volume|ミュート|mute', user_prompt, re.I):
        if re.search(r'ミュート|mute', user_prompt, re.I):
            volume = 0.0
        elif re.search(r'上げ|アップ|大き', user_prompt, re.I):
            volume = 1.5
        elif re.search(r'下げ|ダウン|小さ', user_prompt, re.I):
            volume = 0.5
        else:
            volume = 1.0
        tasks.append(EditTask(type="volume_adjust", params={"volume": volume}))

    color_params: dict = {}
    if re.search(r'明るく|brighten|brightness up', user_prompt, re.I):
        color_params["brightness"] = 0.2
    elif re.search(r'暗く|darken|brightness down', user_prompt, re.I):
        color_params["brightness"] = -0.2
    if re.search(r'コントラストを?上げ|contrast up', user_prompt, re.I):
        color_params["contrast"] = 1.3
    if re.search(r'彩度を?下げ|saturation down', user_prompt, re.I):
        color_params["saturation"] = 0.5
    if re.search(r'モノクロ|白黒|monochrome|grayscale', user_prompt, re.I):
        color_params["saturation"] = 0.0
    if color_params:
        tasks.append(EditTask(type="color_grade", params=color_params))

    if re.search(r"テキスト|文字|タイトル|見出し", user_prompt, re.I) and re.search(r"追加|入れ|表示|乗せ", user_prompt, re.I):
        position = "bottom-right" if re.search(r"右下", user_prompt) else \
                   "bottom-left" if re.search(r"左下", user_prompt) else \
                   "top-right" if re.search(r"右上", user_prompt) else \
                   "top-left" if re.search(r"左上", user_prompt) else "center"
        tasks.append(EditTask(type="text_overlay", params={"text": "テキスト", "position": position}))

    if re.search(r'縦動画|縦型|縦長|ショート', user_prompt, re.I):
        tasks.append(EditTask(type="crop", params={"preset": "9:16"}))
    elif re.search(r'正方形|スクエア|1:1', user_prompt, re.I):
        tasks.append(EditTask(type="crop", params={"preset": "1:1"}))
    elif re.search(r'クロップ|トリミング|crop|trim.*aspect', user_prompt, re.I):
        tasks.append(EditTask(type="crop", params={"preset": "16:9"}))

    if re.search(r'音声を?消|無音にし|ミュート|音を消|音なし|サイレント', user_prompt, re.I):
        tasks.append(EditTask(type="remove_audio", params={}))

    if re.search(r'音声を?抽出|音声だけ取り出|音だけ|音声ファイル|MP3に|WAVに', user_prompt, re.I):
        fmt = "wav" if re.search(r'WAV|wav', user_prompt) else "mp3"
        tasks.append(EditTask(type="extract_audio", params={"format": fmt}))

    if re.search(r'BGMを?追加|BGM入れ|音楽を?追加|音楽入れ|バックグラウンドミュージック', user_prompt, re.I):
        tasks.append(EditTask(type="add_bgm", params={"bgm_file_id": "", "bgm_volume": 0.3}))

    if re.search(r'フィラー|えーあー|口癖|あーうー|えっと.*消|えー.*削除|フィラーワード', user_prompt, re.I):
        tasks.append(EditTask(type="filler_cut", params={}))

    # trim: 頭・尾のカット
    head_trim_m = re.search(r'(?:最初|冒頭|頭)の?\s*(\d+(?:\.\d+)?)\s*秒を?(?:カット|削除|切り落とし|除去|消)', user_prompt)
    if head_trim_m:
        tasks.append(EditTask(type="trim", params={"start_sec": float(head_trim_m.group(1)), "end_sec": -1.0}))

    tail_trim_m = re.search(r'(?:最後|末尾|尾)の?\s*(\d+(?:\.\d+)?)\s*秒を?(?:カット|削除|切り落とし|除去|消)', user_prompt)
    if tail_trim_m:
        tasks.append(EditTask(type="trim", params={"start_sec": 0.0, "end_sec": -float(tail_trim_m.group(1))}))

    if not tasks:
        tasks.append(EditTask(type="silence_cut", params={}))

    return EditPlan(tasks=tasks)


def parse_edit_plan(user_prompt: str) -> EditPlan:
    if not settings.openai_api_key:
        return _fallback_plan(user_prompt)

    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key)
    response = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "edit_plan",
                "strict": True,
                "schema": EDIT_PLAN_SCHEMA,
            },
        },
    )
    raw = response.choices[0].message.content
    if not raw:
        raise ValueError("Empty LLM response")
    data = json.loads(raw)
    return EditPlan.model_validate(data)
