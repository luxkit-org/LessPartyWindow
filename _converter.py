# Released under the MIT License. See LICENSE for details.

from __future__ import annotations

import base64
import json
import os
import ssl
import uuid
from typing import Optional, Tuple
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError

from ._constants import CONVERTER_API_URL


_ssl_context = ssl.create_default_context()

_USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
)


class ImageConversionError(Exception):
    def __init__(self, message: str, code: str = "converter.unknown") -> None:
        super().__init__(message)
        self.code = code


def _download_image_from_url(image_url: str) -> Tuple[bytes, str]:
    headers = {"User-Agent": _USER_AGENT}
    req = Request(image_url, headers=headers)
    try:
        with urlopen(req, timeout=30, context=_ssl_context) as response:
            content_type = response.headers.get("Content-Type", "")
            ext = ".png"
            if "jpeg" in content_type or "jpg" in content_type:
                ext = ".jpg"
            elif "png" in content_type:
                ext = ".png"
            elif "gif" in content_type:
                ext = ".gif"
            elif "bmp" in content_type:
                ext = ".bmp"
            elif "webp" in content_type:
                ext = ".webp"
            return response.read(), ext
    except HTTPError as e:
        raise ImageConversionError(
            f"Failed to download image (HTTP {e.code})",
            code="converter.download_failed",
        )
    except URLError:
        raise ImageConversionError(
            "Failed to download image (network error)",
            code="converter.download_failed",
        )
    except Exception as e:
        raise ImageConversionError(
            f"Failed to download image: {e}",
            code="converter.download_failed",
        )


def _upload_for_conversion(image_data: bytes, filename: str) -> dict:
    boundary = "----FormBoundary" + uuid.uuid4().hex[:16]

    body_parts = [
        (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
            f"Content-Type: application/octet-stream\r\n\r\n"
        ).encode("utf-8"),
        image_data,
        f"\r\n--{boundary}\r\n".encode("utf-8"),
        f'Content-Disposition: form-data; name="target_format"\r\n\r\n'.encode("utf-8"),
        b"ppm",
        f"\r\n--{boundary}--\r\n".encode("utf-8"),
    ]
    body_data = b"".join(body_parts)

    headers = {
        "Content-Type": f"multipart/form-data; boundary={boundary}",
        "Accept": "application/json",
        "User-Agent": _USER_AGENT,
    }

    req = Request(
        CONVERTER_API_URL,
        data=body_data,
        headers=headers,
        method="POST",
    )

    try:
        with urlopen(req, timeout=60, context=_ssl_context) as response:
            raw = response.read()
            return json.loads(raw.decode("utf-8"))
    except HTTPError as e:
        try:
            error_body = json.loads(e.read().decode("utf-8", errors="replace"))
        except Exception:
            error_body = {}
        code = error_body.get("error", "converter.http_error")
        raise ImageConversionError(
            f"Conversion API error (HTTP {e.code}): {error_body.get('error', 'unknown')}",
            code=code,
        )
    except URLError:
        raise ImageConversionError(
            "Conversion API unreachable",
            code="converter.unreachable",
        )
    except json.JSONDecodeError:
        raise ImageConversionError(
            "Invalid JSON response from conversion API",
            code="converter.invalid_response",
        )
    except Exception as e:
        raise ImageConversionError(
            f"Conversion failed: {e}",
            code="converter.unknown",
        )


def convert_to_ppm(
    source: str,
    output_dir: str,
    output_name: Optional[str] = None,
) -> str:
    source_is_url = source.startswith("http://") or source.startswith("https://")

    if source_is_url:
        image_data, ext = _download_image_from_url(source)
        upload_filename = f"image{ext}"
    else:
        if not os.path.isfile(source):
            raise ImageConversionError(
                f"File not found: {source}",
                code="converter.file_not_found",
            )
        with open(source, "rb") as f:
            image_data = f.read()
        upload_filename = os.path.basename(source)

    result = _upload_for_conversion(image_data, upload_filename)

    outputs = result.get("outputs", [])
    if not outputs:
        raise ImageConversionError(
            "No outputs in conversion response",
            code="converter.no_outputs",
        )

    ppm_b64 = outputs[0].get("base64", "")
    if not ppm_b64:
        raise ImageConversionError(
            "Empty base64 data in conversion output",
            code="converter.empty_output",
        )

    ppm_data = base64.b64decode(ppm_b64)

    os.makedirs(output_dir, exist_ok=True)
    base_name = output_name or (
        os.path.splitext(upload_filename)[0] + ".ppm"
    )
    ppm_path = os.path.join(output_dir, base_name)

    counter = 1
    while os.path.exists(ppm_path):
        name, _ = os.path.splitext(base_name)
        ppm_path = os.path.join(output_dir, f"{name}_{counter}.ppm")
        counter += 1

    with open(ppm_path, "wb") as f:
        f.write(ppm_data)

    return os.path.basename(ppm_path)


def get_converter_error_message(error_code: str) -> str:
    messages = {
        "converter.download_failed": "Could not download the image from that URL.",
        "converter.unreachable": "Conversion service is unreachable.",
        "converter.http_error": "Conversion service returned an error.",
        "converter.invalid_response": "Invalid response from conversion service.",
        "converter.no_outputs": "No output was generated by the converter.",
        "converter.empty_output": "Converter produced an empty result.",
        "converter.file_not_found": "Source file not found.",
        "converter.unknown": "An unknown error occurred during conversion.",
    }
    return messages.get(error_code, error_code)
