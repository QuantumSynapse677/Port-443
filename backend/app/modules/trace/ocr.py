"""OCR for photos of leaked pages: PIL preprocessing, OpenCV deskew, one lazily created EasyOCR reader."""

import io

_reader = None
MAX_BYTES = 10 * 1024 * 1024


def _get_reader():
    global _reader
    if _reader is None:
        import easyocr

        _reader = easyocr.Reader(["en"], gpu=False, verbose=False)
    return _reader


def check_image(data: bytes) -> None:
    if len(data) > MAX_BYTES:
        raise ValueError("Image is larger than 10 MB.")
    if not (data.startswith(b"\x89PNG\r\n\x1a\n") or data.startswith(b"\xff\xd8\xff")):
        raise ValueError("Only PNG or JPEG images are accepted.")


def preprocess(data: bytes):
    import cv2
    import numpy as np
    from PIL import Image, ImageOps

    img = ImageOps.autocontrast(Image.open(io.BytesIO(data)).convert("L"))
    if img.width < 1200:
        img = img.resize((img.width * 2, img.height * 2))
    arr = np.array(img)
    coords = np.column_stack(np.where(arr < 128))
    if len(coords) > 50:
        angle = cv2.minAreaRect(coords[:, ::-1].astype(np.float32))[-1]
        angle = angle - 90 if angle > 45 else angle
        if 1 <= abs(angle) <= 15:
            h, w = arr.shape
            rot = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
            arr = cv2.warpAffine(arr, rot, (w, h), flags=cv2.INTER_CUBIC, borderValue=255)
    return arr


def read_text(data: bytes) -> str:
    check_image(data)
    return "\n".join(_get_reader().readtext(preprocess(data), detail=0, paragraph=True))
