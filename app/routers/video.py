from __future__ import annotations

import logging
import shutil
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.config import settings
from app.services.auto_cut import export_transcript_json, process_auto_cut
from app.services.export_video import export_video
from app.services.filler_cut import remove_fillers
from app.services.filler_detector import detect_fillers
from app.services.mosaic_tracker import process_mosaic_job
from app.services.reverse_video import process_reverse
from app.services.subtitle_generator import generate_subtitles
from app.services.video_paths import resolve_video_path
from app.services.range_cut import cut_range
from app.services.speed_change import change_speed
from app.services.volume_adjust import adjust_volume
from app.services.watermark import process_watermark
from app.services.color_grade import color_grade
from app.services.text_overlay import add_text_overlay
from app.services.crop_video import crop_video
from app.services.audio_extract import extract_audio
from app.services.remove_audio import remove_audio
from app.services.bgm_add import bgm_add
from app.services.trim_video import trim_video_path

router = APIRouter(prefix="/api/video", tags=["video"])
logger = logging.getLogger(__name__)


class FillerRemoveRequest(BaseModel):
    file_id: str
    filler_segments: list[dict]


class WatermarkRequest(BaseModel):
    file_id: str
    text: str = "Made with Conform"


def _save_upload(file: UploadFile) -> Path:
    ext = Path(file.filename or "video.mp4").suffix or ".mp4"
    dest = settings.upload_dir / f"{uuid.uuid4().hex}{ext}"
    with dest.open("wb") as f:
        shutil.copyfileobj(file.file, f)
    return dest


@router.post("/upload")
async def upload_video(file: UploadFile = File(...)):
    ct = file.content_type or ""
    if not (ct.startswith("video/") or ct.startswith("audio/")):
        raise HTTPException(400, "Video or audio file required")
    path = _save_upload(file)
    logger.info("Uploaded: %s, size: %d bytes", path.name, path.stat().st_size)
    return {"file_id": path.name, "path": str(path)}


def _resolve_upload(file_id: str) -> Path:
    try:
        return resolve_video_path(file_id)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e


@router.post("/mosaic")
async def mosaic_track(
    file_id: str = Form(...),
    target: Literal["face", "person", "all"] = Form("person"),
    strength: int = Form(14),
):
    inp = _resolve_upload(file_id)
    try:
        out, meta = process_mosaic_job(inp, target=target, mosaic_strength=strength)
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": out.name, "meta": meta}


@router.post("/autocut")
async def autocut(
    file_id: str = Form(...),
    mode: Literal["silence", "text"] = Form("silence"),
    query: str | None = Form(None),
):
    inp = _resolve_upload(file_id)
    try:
        out, meta = process_auto_cut(inp, mode, query)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": out.name, "meta": meta}


@router.post("/transcript")
async def transcript(file_id: str = Form(...)):
    inp = _resolve_upload(file_id)
    try:
        out = export_transcript_json(inp)
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": out.name}


@router.post("/subtitle")
async def subtitle(
    file_id: str = Form(...),
    language: str = Form("ja"),
):
    inp = _resolve_upload(file_id)
    try:
        out, meta = generate_subtitles(inp, language=language)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": out.name, "meta": meta}


@router.post("/reverse")
async def reverse(
    file_id: str = Form(...),
    start_sec: float = Form(...),
    end_sec: float = Form(...),
):
    inp = _resolve_upload(file_id)
    try:
        out, meta = process_reverse(inp, start_sec, end_sec)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": out.name, "meta": meta}


@router.post("/detect-fillers")
async def detect_filler_words(file_id: str = Form(...)):
    """
    動画を文字起こししてフィラーワードを検出する。
    処理に時間がかかる（Whisper）ため、完了まで待つ。
    """
    inp = _resolve_upload(file_id)
    try:
        result = detect_fillers(inp)
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return result


@router.post("/remove-fillers")
async def remove_filler_words(req: FillerRemoveRequest):
    """
    指定されたフィラー区間を削除した動画を返す。
    """
    inp = _resolve_upload(req.file_id)

    if not req.filler_segments:
        raise HTTPException(400, "filler_segments が空です")

    try:
        out, meta = remove_fillers(inp, req.filler_segments)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e

    return {"output_id": out.name, "meta": meta}


@router.post("/range-cut")
async def range_cut_video(body: dict):
    file_id = body.get("file_id")
    start = float(body.get("start", 0))
    end = float(body.get("end", 0))
    if not file_id or end <= start:
        raise HTTPException(status_code=400, detail="Invalid parameters")
    try:
        output_id = cut_range(str(file_id), start, end)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": output_id}


@router.post("/speed")
async def speed_change_video(body: dict):
    file_id = body.get("file_id")
    speed = float(body.get("speed", 1.0))
    if not file_id:
        raise HTTPException(status_code=400, detail="file_id required")
    if speed <= 0:
        raise HTTPException(status_code=400, detail="speed must be positive")
    try:
        output_id = change_speed(str(file_id), speed)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": output_id}


@router.post("/volume")
async def volume_adjust_video(body: dict):
    file_id = body.get("file_id")
    volume = float(body.get("volume", 1.0))
    if not file_id:
        raise HTTPException(status_code=400, detail="file_id required")
    if volume < 0:
        raise HTTPException(status_code=400, detail="volume must be >= 0")
    try:
        output_id = adjust_volume(str(file_id), volume)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": output_id}


@router.post("/watermark")
async def watermark(req: WatermarkRequest):
    inp = _resolve_upload(req.file_id)
    try:
        out, _ = process_watermark(inp, req.text)
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": out.name}


class ColorGradeRequest(BaseModel):
    file_id: str
    brightness: float = 0.0
    contrast: float = 1.0
    saturation: float = 1.0
    gamma: float = 1.0


@router.post("/color-grade")
async def color_grade_video(req: ColorGradeRequest):
    try:
        output_id = color_grade(
            req.file_id,
            brightness=req.brightness,
            contrast=req.contrast,
            saturation=req.saturation,
            gamma=req.gamma,
        )
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": output_id}


class TextOverlayRequest(BaseModel):
    file_id: str
    text: str
    position: str = "center"
    font_size: int = 40
    color: str = "white"
    start_time: float = 0.0
    end_time: float = -1.0


@router.post("/text-overlay")
async def text_overlay(req: TextOverlayRequest):
    try:
        output_id = add_text_overlay(
            req.file_id,
            text=req.text,
            position=req.position,
            font_size=req.font_size,
            color=req.color,
            start_time=req.start_time,
            end_time=req.end_time,
        )
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": output_id}


class CropRequest(BaseModel):
    file_id: str
    preset: str = ""
    x: int = 0
    y: int = 0
    width: int = -1
    height: int = -1


@router.post("/crop")
async def crop_video_endpoint(req: CropRequest):
    try:
        output_id = crop_video(
            req.file_id,
            x=req.x,
            y=req.y,
            width=req.width,
            height=req.height,
            preset=req.preset,
        )
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": output_id}


class ExtractAudioRequest(BaseModel):
    file_id: str
    format: str = "mp3"


class RemoveAudioRequest(BaseModel):
    file_id: str


class AddBgmRequest(BaseModel):
    file_id: str
    bgm_file_id: str
    bgm_volume: float = 0.3


@router.post("/extract-audio")
async def extract_audio_endpoint(req: ExtractAudioRequest):
    try:
        output_id = extract_audio(req.file_id, req.format)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": output_id}


@router.post("/remove-audio")
async def remove_audio_endpoint(req: RemoveAudioRequest):
    try:
        output_id = remove_audio(req.file_id)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": output_id}


@router.post("/add-bgm")
async def add_bgm_endpoint(req: AddBgmRequest):
    try:
        output_id = bgm_add(req.file_id, req.bgm_file_id, req.bgm_volume)
    except FileNotFoundError as e:
        raise HTTPException(404, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": output_id}


class ExportRequest(BaseModel):
    file_id: str
    format: Literal["mp4", "webm", "mov"] = "mp4"
    resolution: Literal["original", "1080p", "720p", "480p"] = "original"
    quality: Literal["high", "medium", "low"] = "medium"
    include_audio: bool = True


@router.post("/export")
async def export_video_endpoint(req: ExportRequest):
    inp = _resolve_upload(req.file_id)
    try:
        out, meta = export_video(
            inp,
            format=req.format,
            resolution=req.resolution,
            quality=req.quality,
            include_audio=req.include_audio,
        )
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": out.name, "filename": out.name, "size_bytes": meta["size_bytes"]}


_MEDIA_TYPES: dict[str, str] = {
    ".mp4": "video/mp4",
    ".mov": "video/quicktime",
    ".avi": "video/x-msvideo",
    ".mkv": "video/x-matroska",
    ".webm": "video/webm",
    ".mp3": "audio/mpeg",
    ".wav": "audio/wav",
    ".m4a": "audio/mp4",
}
_SEARCH_EXTS = [".mp4", ".mp3", ".wav", ".mov", ".webm", ".mkv", ".m4a", ".avi"]


@router.get("/info/{file_id}")
async def video_info(file_id: str):
    """動画のメタ情報（長さ・解像度・fps・ファイルサイズ）を返す。"""
    import json as _json
    inp = _resolve_upload(file_id)
    try:
        probe = __import__("subprocess").run(
            [
                "ffprobe", "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=width,height,r_frame_rate,duration,codec_name:format=duration,size",
                "-of", "json",
                str(inp),
            ],
            capture_output=True, text=True,
        )
        data = _json.loads(probe.stdout or "{}")
        streams = data.get("streams", [{}])
        fmt = data.get("format", {})
        vstream = streams[0] if streams else {}

        fps_raw = vstream.get("r_frame_rate", "0/1")
        try:
            num, den = fps_raw.split("/")
            fps = round(float(num) / float(den), 3) if float(den) else 0.0
        except Exception:
            fps = 0.0

        duration = float(vstream.get("duration") or fmt.get("duration") or 0)
        return {
            "file_id": file_id,
            "width": vstream.get("width"),
            "height": vstream.get("height"),
            "fps": fps,
            "duration_sec": round(duration, 3),
            "codec": vstream.get("codec_name"),
            "size_bytes": int(fmt.get("size") or inp.stat().st_size),
        }
    except Exception as e:
        raise HTTPException(500, str(e)) from e


@router.get("/thumbnail/{file_id}")
async def video_thumbnail(file_id: str, t: float = 1.0):
    """動画のサムネイル画像（JPEG）を返す。t=オフセット秒。"""
    import subprocess as _sub, uuid as _uuid
    inp = _resolve_upload(file_id)
    thumb = settings.output_dir / f"thumb_{_uuid.uuid4().hex[:8]}.jpg"
    try:
        proc = _sub.run(
            [
                "ffmpeg", "-y",
                "-ss", str(t),
                "-i", str(inp),
                "-frames:v", "1",
                "-vf", "scale=640:-2",
                "-q:v", "5",
                str(thumb),
            ],
            capture_output=True,
        )
        if proc.returncode != 0 or not thumb.exists():
            proc2 = _sub.run(
                ["ffmpeg", "-y", "-i", str(inp), "-frames:v", "1", "-vf", "scale=640:-2", "-q:v", "5", str(thumb)],
                capture_output=True,
            )
            if proc2.returncode != 0:
                raise HTTPException(500, "サムネイル生成に失敗しました")
        return FileResponse(str(thumb), media_type="image/jpeg",
                            headers={"Cache-Control": "max-age=3600"})
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(500, str(e)) from e


class TrimRequest(BaseModel):
    file_id: str
    start_sec: float = 0.0
    end_sec: float = -1.0


@router.post("/trim")
async def trim_video_endpoint(req: TrimRequest):
    """動画を [start_sec, end_sec] の範囲に切り抜く。end_sec=-1で終端まで。"""
    inp = _resolve_upload(req.file_id)
    try:
        out, meta = trim_video_path(inp, req.start_sec, req.end_sec)
    except ValueError as e:
        raise HTTPException(400, str(e)) from e
    except Exception as e:
        raise HTTPException(500, str(e)) from e
    return {"output_id": out.name, "meta": meta}


@router.get("/download/{output_id}")
async def download(output_id: str):
    for base_dir in (settings.output_dir, settings.upload_dir):
        path = base_dir / output_id
        if path.exists():
            ext = path.suffix.lower()
            media_type = _MEDIA_TYPES.get(ext, "application/octet-stream")
            return FileResponse(
                path,
                media_type=media_type,
                headers={"Content-Disposition": f'attachment; filename="{output_id}"'},
            )

    for ext in _SEARCH_EXTS:
        for base_dir in (settings.output_dir, settings.upload_dir):
            path = base_dir / f"{output_id}{ext}"
            if path.exists():
                filename = f"{output_id}{ext}"
                media_type = _MEDIA_TYPES.get(ext, "application/octet-stream")
                return FileResponse(
                    path,
                    media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="{filename}"'},
                )

    raise HTTPException(404, "Output not found")
