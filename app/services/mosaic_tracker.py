"""YOLO + OpenCV: track targets and apply pixel mosaic."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Literal

import cv2
import numpy as np
from ultralytics import YOLO

from app.config import settings

TargetClass = Literal["face", "person", "all"]


def _pixelate(roi: np.ndarray, blocks: int = 12) -> np.ndarray:
    h, w = roi.shape[:2]
    if h < 2 or w < 2:
        return roi
    small = cv2.resize(roi, (max(1, w // blocks), max(1, h // blocks)), interpolation=cv2.INTER_LINEAR)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_NEAREST)


def _class_ids(target: TargetClass) -> set[int] | None:
    # COCO: 0 person — faces via YOLO doesn't have face class; use person or all
    if target == "person":
        return {0}
    if target == "face":
        return {0}  # person bbox as proxy for prototype
    return None


def apply_mosaic_tracking(
    input_path: Path,
    output_path: Path,
    target: TargetClass = "person",
    mosaic_strength: int = 14,
    tracker: str = "bytetrack.yaml",
) -> dict:
    model = YOLO(settings.yolo_model)
    cap = cv2.VideoCapture(str(input_path))
    if not cap.isOpened():
        raise ValueError(f"Cannot open video: {input_path}")

    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    tmp_path = output_path.with_suffix(".tmp.mp4")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(tmp_path), fourcc, fps, (w, h))

    allowed = _class_ids(target)
    frame_idx = 0
    tracked_boxes: list[tuple[int, int, int, int]] = []

    while True:
        ok, frame = cap.read()
        if not ok:
            break

        results = model.track(
            frame,
            persist=True,
            tracker=tracker,
            verbose=False,
            classes=list(allowed) if allowed else None,
        )

        boxes: list[tuple[int, int, int, int]] = []
        if results and results[0].boxes is not None and len(results[0].boxes):
            for box in results[0].boxes:
                xyxy = box.xyxy[0].cpu().numpy().astype(int)
                x1, y1, x2, y2 = xyxy
                x1, y1 = max(0, x1), max(0, y1)
                x2, y2 = min(w, x2), min(h, y2)
                if x2 > x1 and y2 > y1:
                    boxes.append((x1, y1, x2, y2))

        tracked_boxes = boxes if boxes else tracked_boxes
        for x1, y1, x2, y2 in tracked_boxes:
            roi = frame[y1:y2, x1:x2]
            frame[y1:y2, x1:x2] = _pixelate(roi, mosaic_strength)

        writer.write(frame)
        frame_idx += 1

    cap.release()
    writer.release()

    # H.264に再エンコード（ブラウザ互換）
    import subprocess

    encode = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(tmp_path),
            "-c:v",
            "libx264",
            "-preset",
            "fast",
            "-crf",
            "23",
            "-c:a",
            "copy",
            str(output_path),
        ],
        capture_output=True,
        text=True,
    )
    tmp_path.unlink(missing_ok=True)
    if encode.returncode != 0:
        raise RuntimeError(f"H.264 encoding failed: {encode.stderr}")

    return {
        "frames_processed": frame_idx,
        "fps": fps,
        "resolution": f"{w}x{h}",
        "target": target,
    }


def process_mosaic_job(
    input_path: Path,
    target: TargetClass = "person",
    mosaic_strength: int = 14,
) -> tuple[Path, dict]:
    job_id = uuid.uuid4().hex[:12]
    out = settings.output_dir / f"mosaic_{job_id}.mp4"
    meta = apply_mosaic_tracking(input_path, out, target=target, mosaic_strength=mosaic_strength)
    return out, meta
