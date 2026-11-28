"""Headcount from a class photo - Strategy pattern.

Every counter implements the same interface, so the rest of the system does
not care which model counted. Photos are processed in memory and never saved;
no face recognition / identification is performed - only a number is returned.
"""
import base64
import io
import os
import re
from abc import ABC, abstractmethod


class HeadcountError(Exception):
    pass


class HeadcountService(ABC):
    name = "base"

    @abstractmethod
    def count(self, image_bytes: bytes) -> int:
        """Return the number of people in the photo."""


class YoloCounter(HeadcountService):
    """Offline person detection (YOLOv8 nano). pip install ultralytics."""
    name = "yolo"

    def __init__(self, weights: str = "yolov8n.pt", confidence: float = 0.25):
        from ultralytics import YOLO  # imported lazily: optional dependency
        self._model = YOLO(weights)
        self._conf = confidence

    def count(self, image_bytes: bytes) -> int:
        from PIL import Image
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        results = self._model(img, classes=[0], conf=self._conf, verbose=False)  # class 0 = person
        return len(results[0].boxes)


class GeminiCounter(HeadcountService):
    """Vision LLM through the Gemini REST API (free tier key from aistudio.google.com)."""
    name = "gemini"
    PROMPT = ("Count the number of people visible in this classroom photo. "
              "Include people who are partly hidden. Reply with a single integer only.")

    def __init__(self, api_key: str, model: str = "gemini-2.5-flash"):
        if not api_key:
            raise HeadcountError("GEMINI_API_KEY is missing")
        self._key = api_key
        self._model = model

    def count(self, image_bytes: bytes) -> int:
        import requests
        image_bytes = _to_small_jpeg(image_bytes)
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{self._model}:generateContent")
        body = {"contents": [{"parts": [
            {"text": self.PROMPT},
            {"inline_data": {"mime_type": "image/jpeg",
                             "data": base64.b64encode(image_bytes).decode()}},
        ]}]}
        r = requests.post(url, params={"key": self._key}, json=body, timeout=60)
        if r.status_code != 200:
            raise HeadcountError(f"Gemini error {r.status_code}: {r.text[:200]}")
        try:
            text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as e:
            raise HeadcountError(f"Unexpected Gemini response: {e}")
        return parse_count(text)


class OpenCVFaceCounter(HeadcountService):
    """Baseline: Haar cascade face detection (ships with opencv-python).
    Weak for classrooms (misses turned / hidden heads) - kept for comparison."""
    name = "opencv"

    def __init__(self):
        import cv2
        path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        self._cv2 = cv2
        self._clf = cv2.CascadeClassifier(path)
        if self._clf.empty():
            raise HeadcountError("Haar cascade file not found")

    def count(self, image_bytes: bytes) -> int:
        import numpy as np
        cv2 = self._cv2
        img = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_GRAYSCALE)
        if img is None:
            raise HeadcountError("Could not read image")
        faces = self._clf.detectMultiScale(img, scaleFactor=1.1, minNeighbors=5, minSize=(20, 20))
        return len(faces)


def _to_small_jpeg(image_bytes: bytes, max_side: int = 1600) -> bytes:
    """Any phone format -> JPEG, downsized (faster upload, same count)."""
    from PIL import Image
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    img.thumbnail((max_side, max_side))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return buf.getvalue()


def parse_count(text: str) -> int:
    m = re.search(r"\d+", text or "")
    if not m:
        raise HeadcountError(f"No number in model answer: {text!r}")
    return int(m.group())


def build_counter(provider: str = "auto") -> HeadcountService:
    """Factory. 'auto' = Gemini if a key is set, else YOLO if installed, else OpenCV."""
    provider = (provider or "auto").lower()
    key = os.getenv("GEMINI_API_KEY", "")
    model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    if provider == "gemini":
        return GeminiCounter(key, model)
    if provider == "yolo":
        return YoloCounter()
    if provider == "opencv":
        return OpenCVFaceCounter()
    # auto
    if key:
        return GeminiCounter(key, model)
    try:
        return YoloCounter()
    except ImportError:
        return OpenCVFaceCounter()
