"""Line-ending alignment helper for viewer scripts (LF <-> CRLF vs diagnose.json spans)."""
from typing import Any


def align_text_to_scene_spans(raw_text: str, scenes: list[dict[str, Any]]) -> str:
    """Align raw text line endings (LF / CRLF) with diagnose.json scene spans.

    Handles both mismatch directions without altering texts that already match:
    1. `text.txt` is stored as LF (or mixed) while `diagnose.json` spans were indexed
       against CRLF (e.g. `000148_000751`, `000119_001738`).
    2. `text.txt` is stored as CRLF while `diagnose.json` spans were indexed against LF
       (e.g. Windows `core.autocrlf=true` checkout of LF-indexed works).
    """
    if not scenes:
        return raw_text
    max_end = max((sc["span"]["end"] for sc in scenes), default=0)
    if max_end <= 0:
        return raw_text

    if max_end > len(raw_text):
        crlf_text = raw_text.replace("\r\n", "\n").replace("\n", "\r\n")
        if max_end <= len(crlf_text):
            return crlf_text
        return raw_text

    if "\r\n" in raw_text:
        lf_text = raw_text.replace("\r\n", "\n")
        if max_end <= len(lf_text):
            raw_rstrip = len(raw_text.rstrip("\r\n"))
            lf_rstrip = len(lf_text.rstrip("\n"))
            if max_end in (len(lf_text), lf_rstrip) and max_end not in (len(raw_text), raw_rstrip):
                return lf_text
        return raw_text

    raw_rstrip = len(raw_text.rstrip("\n"))
    if max_end > raw_rstrip and max_end != len(raw_text):
        crlf_text = raw_text.replace("\n", "\r\n")
        if max_end == len(crlf_text.rstrip("\r\n")):
            return crlf_text
    return raw_text
