"""Headcount from a class photo - Strategy pattern.

Every counter implements the same interface, so the rest of the system does
not care which model counted. Photos are processed in memory and never saved;
no face recognition / identification is performed - only a number is returned.

Why several counters: each has a different trade-off, and we compare them in the
tools report.
- GeminiCounter: vision LLM, best with crowded/partly hidden people; needs internet + API key.
- YoloCounter: offline person detector, no API key; extra install (ultralytics).
- OpenCVFaceCounter: always available baseline (ships with opencv-python); weak in classrooms.
- Manual entry (in app.py): the lecturer can always type the number if a model fails.
"""
import base64
import io
import os
import re
from abc import ABC, abstractmethod

# Chosen by measurement (docs/headcount-results.md, sections 3 and 7): gemini-2.5-flash was
# retired (HTTP 404); gemini-3.5-flash was accurate but took 30-57 s and was often
# overloaded; gemini-3.5-flash-lite with thinking level "high" took ~12 s (5-23 s) with an
# error of about 2 people. Both can be changed in .env (GEMINI_MODEL, GEMINI_THINKING).
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_GEMINI_THINKING = "high"     # minimal / low / medium / high; "" or "default" = model default
GEMINI_TIMEOUT_SECONDS = 90


class HeadcountError(Exception):
    """Raised when a counter cannot produce a number (bad image, API error, no number)."""
    pass


class HeadcountService(ABC):
    """Strategy interface: "give me a photo, I return how many people are in it".

    app.py only calls `counter.count(bytes)` and reads `counter.name`, so a new model
    can be added without touching the routes, the trust rule or the report
    (open/closed principle). Tests plug in a FakeCounter through the same interface.
    """
    name = "base"

    @abstractmethod
    def count(self, image_bytes: bytes) -> int:
        """Return the number of people in the photo."""


class YoloCounter(HeadcountService):
    """Offline person detection (YOLOv8 nano). pip install ultralytics."""
    name = "yolo"

    def __init__(self, weights: str = "yolov8n.pt", confidence: float = 0.25):
        """Load the model once (first run downloads ~6 MB). Raises ImportError if
        ultralytics is not installed, or another error if the model cannot load;
        build_counter("auto") then falls back to OpenCV."""
        from ultralytics import YOLO  # imported lazily: optional dependency
        self._model = YOLO(weights)
        self._conf = confidence

    def count(self, image_bytes: bytes) -> int:
        """Return the number of 'person' boxes detected in the image."""
        from PIL import Image
        # The image is decoded from bytes in memory - it is never written to disk.
        img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
        results = self._model(img, classes=[0], conf=self._conf, verbose=False)  # class 0 = person
        return len(results[0].boxes)


class GeminiCounter(HeadcountService):
    """Vision LLM through the Gemini REST API (free tier key from aistudio.google.com)."""
    name = "gemini"
    # The prompt asks only for a number - not who the people are (no identification).
    PROMPT = ("Count the number of people visible in this classroom photo. "
              "Include people who are partly hidden. Reply with a single integer only.")

    def __init__(self, api_key: str, model: str = DEFAULT_GEMINI_MODEL,
                 thinking=DEFAULT_GEMINI_THINKING):
        """Raises HeadcountError if no API key is given. `thinking` = Gemini thinking level
        (less thinking = faster answer); empty / "default" = let the model decide."""
        if not api_key:
            raise HeadcountError("GEMINI_API_KEY is missing")
        self._key = api_key
        self._model = model
        level = (thinking or "").strip().lower()
        self._thinking = "" if level == "default" else level

    def count(self, image_bytes: bytes) -> int:
        """Send the (downsized) photo to Gemini and parse the number from its answer.
        Raises HeadcountError on HTTP errors or an answer without a number."""
        import requests
        image_bytes = _to_small_jpeg(image_bytes)
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{self._model}:generateContent")
        body = {"contents": [{"parts": [
            {"text": self.PROMPT},
            {"inline_data": {"mime_type": "image/jpeg",
                             "data": base64.b64encode(image_bytes).decode()}},
        ]}]}
        if self._thinking:
            # REST field of generateContent; an unsupported level -> HTTP 400 -> HeadcountError.
            body["generationConfig"] = {"thinkingConfig": {"thinkingLevel": self._thinking}}
        r = requests.post(url, params={"key": self._key}, json=body, timeout=GEMINI_TIMEOUT_SECONDS)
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
        """Load the frontal-face cascade. Raises HeadcountError if the file is missing."""
        import cv2
        path = os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml")
        self._cv2 = cv2
        self._clf = cv2.CascadeClassifier(path)
        if self._clf.empty():
            raise HeadcountError("Haar cascade file not found")

    def count(self, image_bytes: bytes) -> int:
        """Return the number of faces detected (detection only, not recognition)."""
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
    """Extract the first integer from a model's text answer ('There are 31 people' -> 31).
    Raises HeadcountError if there is no number."""
    # LLMs sometimes answer with a sentence even when asked for a number only.
    m = re.search(r"\d+", text or "")
    if not m:
        raise HeadcountError(f"No number in model answer: {text!r}")
    return int(m.group())


def build_counter(provider: str = "auto") -> HeadcountService:
    """Factory. 'auto' = Gemini if a key is set, else YOLO if installed, else OpenCV.

    Factory pattern: the choice of concrete Strategy is made in one place, from the
    HEADCOUNT_PROVIDER setting in .env, so app.py never names a concrete class.
    """
    provider = (provider or "auto").lower()
    key = os.getenv("GEMINI_API_KEY", "")
    model = os.getenv("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL
    thinking = os.getenv("GEMINI_THINKING", DEFAULT_GEMINI_THINKING)
    if provider == "gemini":
        return GeminiCounter(key, model, thinking)
    if provider == "yolo":
        return YoloCounter()
    if provider == "opencv":
        return OpenCVFaceCounter()
    # auto: best available option first, always ending with one that needs nothing extra.
    # This choice is made ONCE, when the counter is built. If Gemini later fails during the
    # lecture, the app answers 502 and the lecturer types the number - it does NOT switch to
    # OpenCV/YOLO, which found only ~1/3 of the students on real photos (false RED).
    if key:
        return GeminiCounter(key, model, thinking)
    try:
        return YoloCounter()
    except Exception:  # noqa: BLE001 - not installed (ImportError) OR installed but the model
        # cannot load (e.g. weights download fails offline): use the offline baseline instead.
        return OpenCVFaceCounter()
