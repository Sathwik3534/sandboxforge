"""Wire protocol between the worker and the in-container shim (sfwrap).

* worker -> container: an *outer* tar on stdin built here (trusted).
* container -> worker: one ``SFRAME1`` frame on stdout. The frame is produced
  by uid-0 sfwrap after all user processes are dead, but the worker still
  parses it defensively (strict regex, bounded integers, exact lengths).
"""

from __future__ import annotations

import io
import re
import tarfile
import time
from dataclasses import dataclass

FRAME_RE = re.compile(
    rb"^SFRAME1 status=(?P<status>[a-z_]{1,32}) exit=(?P<exit>\d{1,3}) wall_us=(?P<wall_us>\d{1,15}) "
    rb"cpu_us=(?P<cpu_us>\d{1,15}) mem_peak=(?P<mem_peak>\d{1,15}) mem_base=(?P<mem_base>\d{1,15}) "
    rb"oom=(?P<oom>\d{1,9}) out_total=(?P<out_total>\d{1,15}) out=(?P<out>\d{1,12}) "
    rb"err_total=(?P<err_total>\d{1,15}) err=(?P<err>\d{1,12}) art=(?P<art>\d{1,12})\n"
)
MAX_HEADER = 512


class ProtocolError(Exception):
    pass


@dataclass(frozen=True, slots=True)
class Frame:
    status: str
    exit_code: int
    wall_us: int
    cpu_us: int
    mem_peak: int
    mem_base: int
    oom_kills: int
    out_total: int
    err_total: int
    stdout: bytes
    stderr: bytes
    artifact: bytes


def _add_file(tf: tarfile.TarFile, name: str, data: bytes, mode: int = 0o644) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mode = mode
    info.mtime = int(time.time())
    info.uid = info.gid = 0
    info.uname = info.gname = ""
    tf.addfile(info, io.BytesIO(data))


def build_files_tar(files: dict[str, bytes], mode: int = 0o644) -> bytes:
    """Tar of plain files with names chosen by *us* (never by the user)."""
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tf:
        for name, data in files.items():
            if "/" in name or name.startswith(".") or not name:
                raise ValueError(f"refusing unsafe file name {name!r}")
            _add_file(tf, name, data, mode)
    return buf.getvalue()


def build_outer_tar(payload_tar: bytes | None, stdin: bytes | None) -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.PAX_FORMAT) as tf:
        if payload_tar is not None:
            _add_file(tf, "payload.tar", payload_tar, 0o600)
        _add_file(tf, "input", stdin or b"", 0o600)
    return buf.getvalue()


def parse_frame(raw: bytes, *, max_out: int, max_err: int, max_art: int) -> Frame:
    m = FRAME_RE.match(raw[:MAX_HEADER])
    if not m:
        raise ProtocolError("missing or malformed frame header")
    g = m.groupdict()
    out_n, err_n, art_n = int(g["out"]), int(g["err"]), int(g["art"])
    if out_n > max_out or err_n > max_err or art_n > max_art:
        raise ProtocolError("frame section exceeds negotiated cap")
    body = raw[m.end() :]
    if len(body) != out_n + err_n + art_n:
        raise ProtocolError(f"frame length mismatch ({len(body)} != {out_n + err_n + art_n})")
    return Frame(
        status=g["status"].decode(),
        exit_code=int(g["exit"]),
        wall_us=int(g["wall_us"]),
        cpu_us=int(g["cpu_us"]),
        mem_peak=int(g["mem_peak"]),
        mem_base=int(g["mem_base"]),
        oom_kills=int(g["oom"]),
        out_total=int(g["out_total"]),
        err_total=int(g["err_total"]),
        stdout=body[:out_n],
        stderr=body[out_n : out_n + err_n],
        artifact=body[out_n + err_n :],
    )
