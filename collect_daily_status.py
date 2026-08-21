#!/usr/bin/env python3
"""Write a small, redacted host-health snapshot for the DGST n8n briefing."""

from __future__ import annotations

import json
import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path


OUTPUT_PATH = Path("/mnt/dgst/volume/xfs_data/n8n/local_files/daily_system_status.json")
MAX_PROCESSES = 10
MAX_COMMAND_LENGTH = 240
SECRET_ASSIGNMENT = re.compile(r"(?i)(password|passwd|pwd|token|api[_-]?key|secret|authorization|bearer)([=:])([^\s,;]+)")
URL_CREDENTIALS = re.compile(r"(?i)(://[^\s/:@]+:)([^\s@/]+)(@)")


def run(command: list[str], timeout: int = 15) -> tuple[str, str, int]:
    try:
        completed = subprocess.run(command, check=False, capture_output=True, text=True, timeout=timeout)
        return completed.stdout.strip(), completed.stderr.strip(), completed.returncode
    except subprocess.TimeoutExpired:
        return "", f"timeout after {timeout}s", 124
    except OSError as error:
        return "", str(error), 1


def redact(command: str) -> str:
    value = URL_CREDENTIALS.sub(r"\1***\3", command)
    return SECRET_ASSIGNMENT.sub(r"\1\2***", value)[:MAX_COMMAND_LENGTH]


def failed_services() -> dict:
    output, error, exit_code = run(["systemctl", "--failed", "--no-legend", "--plain", "--no-pager"])
    services = []
    for line in output.splitlines():
        fields = line.split(None, 4)
        if len(fields) >= 4:
            services.append({"unit": fields[0], "load": fields[1], "active": fields[2], "sub": fields[3], "description": fields[4] if len(fields) == 5 else ""})
    return {"status": "ok" if exit_code == 0 else "error", "count": len(services), "services": services[:20], "error": error[:300] if error else None}


def processes(sort_key: str) -> list[dict]:
    output, error, exit_code = run(["ps", "-eo", "pid=,ppid=,user=,comm=,%cpu=,%mem=,args=", f"--sort=-{sort_key}"])
    if exit_code != 0:
        return [{"error": error[:300] or "ps failed"}]
    rows = []
    collector_pid = os.getpid()
    for line in output.splitlines():
        fields = line.split(None, 6)
        if len(fields) == 7:
            pid, ppid, user, comm, cpu_pct, mem_pct, args = fields
            if int(pid) == collector_pid or comm == "ps":
                continue
            rows.append({"pid": int(pid), "ppid": int(ppid), "user": user, "comm": comm, "cpu_pct": float(cpu_pct), "mem_pct": float(mem_pct), "args": redact(args)})
            if len(rows) >= MAX_PROCESSES:
                break
    return rows


def main() -> None:
    payload = {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "collector": {"name": "dgst-host-status-collector", "version": 2, "status": "ok"},
        "system_errors": {"failed_services": failed_services()},
        "resource_usage": {"top_cpu_processes": processes("%cpu"), "top_mem_processes": processes("%mem")},
    }
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=OUTPUT_PATH.parent, delete=False) as temporary:
        json.dump(payload, temporary, ensure_ascii=False, separators=(",", ":"))
        temporary.write("\n")
        temporary_path = Path(temporary.name)
    os.chmod(temporary_path, 0o644)
    os.replace(temporary_path, OUTPUT_PATH)


if __name__ == "__main__":
    main()
