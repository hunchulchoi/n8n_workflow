#!/usr/bin/env python3
import json
import os
import subprocess
import glob
from datetime import datetime, timedelta

OUTPUT_PATH = "/mnt/dgst/volume/xfs_data/n8n/local_files/daily_system_status.json"

def run_cmd(cmd, timeout=30):
    try:
        res = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout)
        return res.stdout.strip(), res.stderr.strip(), res.returncode
    except subprocess.TimeoutExpired:
        return "", "Command timed out", -1
    except Exception as e:
        return "", str(e), -1

def check_backups():
    status = {"postgres": {}, "minio": {}}
    
    # 1. Postgres Backup Check
    pg_dir = "/mnt/dgst/backup/postgres"
    if os.path.exists(pg_dir):
        files = glob.glob(os.path.join(pg_dir, "postgres_backup_*.sql.gz"))
        if files:
            files.sort(key=lambda x: os.path.getmtime(x), reverse=True)
            latest = files[0]
            mtime = datetime.fromtimestamp(os.path.getmtime(latest))
            size_mb = round(os.path.getsize(latest) / (1024 * 1024), 2)
            age_hours = (datetime.now() - mtime).total_seconds() / 3600.0
            status["postgres"] = {
                "latest_file": os.path.basename(latest),
                "timestamp": mtime.strftime("%Y-%m-%d %H:%M:%S"),
                "size_mb": size_mb,
                "age_hours": round(age_hours, 1),
                "status": "OK" if age_hours < 26 else "WARNING_STALE"
            }
        else:
            status["postgres"] = {"status": "NO_BACKUP_FILES_FOUND"}
    else:
        status["postgres"] = {"status": "DIR_NOT_FOUND"}

    # Postgres Backup Log
    pg_logs = glob.glob("/mnt/dgst/volume/xfs_data/logs/backups/postgres-backup-*.log")
    if pg_logs:
        pg_logs.sort(reverse=True)
        out, _, _ = run_cmd(f"tail -n 15 {pg_logs[0]}")
        status["postgres"]["recent_log"] = out

    # 2. Minio Backup Check
    minio_logs = glob.glob("/mnt/dgst/volume/xfs_data/logs/backups/minio-backup-*.log")
    if minio_logs:
        minio_logs.sort(reverse=True)
        out, _, _ = run_cmd(f"tail -n 15 {minio_logs[0]}")
        status["minio"]["recent_log"] = out
        status["minio"]["status"] = "OK" if "MinIO backup completed" in out else "CHECK_LOG"
    else:
        status["minio"]["status"] = "NO_LOGS"

    return status

def check_server_updates():
    status = {}
    
    # Uptime & Last Reboot
    uptime_s, _, _ = run_cmd("uptime -s")
    uptime_p, _, _ = run_cmd("uptime -p")
    status["last_reboot"] = uptime_s
    status["uptime"] = uptime_p
    
    # Reboot Required Check
    reboot_required = os.path.exists("/run/reboot-required")
    status["reboot_required"] = reboot_required
    if reboot_required and os.path.exists("/run/reboot-required.pkgs"):
        with open("/run/reboot-required.pkgs", "r") as f:
            status["reboot_required_pkgs"] = [line.strip() for line in f if line.strip()]
    else:
        status["reboot_required_pkgs"] = []

    # Upgradable packages check
    apt_out, _, _ = run_cmd("apt list --upgradable 2>/dev/null | grep -v 'Listing...'")
    upgradable_list = [line for line in apt_out.splitlines() if line.strip()]
    status["upgradable_count"] = len(upgradable_list)
    status["upgradable_packages"] = upgradable_list[:10]

    # Recent APT Maintenance Log
    apt_logs = glob.glob("/mnt/dgst/volume/xfs_data/logs/backups/apt-maintenance-*.log")
    if apt_logs:
        apt_logs.sort(reverse=True)
        out, _, _ = run_cmd(f"tail -n 20 {apt_logs[0]}")
        status["recent_maintenance_log"] = out

    return status

def check_system_errors():
    status = {}
    
    # 1. Failed Systemd Services
    failed_svcs, _, _ = run_cmd("systemctl --failed --no-pager --plain")
    failed_lines = [l for l in failed_svcs.splitlines() if "0 loaded units listed" not in l and l.strip()]
    status["failed_services"] = failed_lines[:10]
    
    # 2. Journald 24h Error/Critical logs (Priority <= 3: err, crit, alert, emerg)
    journal_errs, _, _ = run_cmd("journalctl --since '24 hours ago' -p 3 -n 40 --no-pager")
    status["journal_errors_sample"] = [l for l in journal_errs.splitlines() if l.strip()][:30]
    
    # 3. Kernel dmesg errors
    dmesg_errs, _, _ = run_cmd("dmesg -T --level=err,crit,alert,emerg 2>/dev/null | tail -n 20")
    status["kernel_errors_sample"] = [l for l in dmesg_errs.splitlines() if l.strip()][:20]

    return status

def check_falco_alerts():
    status = {"total_events": 0, "by_priority": {}, "by_rule": {}, "critical_samples": []}
    out, _, code = run_cmd("docker logs --since 24h falco 2>&1", timeout=30)
    if code == 0 and out:
        for line in out.splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                event = json.loads(line)
                prio = event.get("priority", "Unknown")
                rule = event.get("rule", "Unknown")
                status["total_events"] += 1
                status["by_priority"][prio] = status["by_priority"].get(prio, 0) + 1
                status["by_rule"][rule] = status["by_rule"].get(rule, 0) + 1
                
                # Critical / Error 샘플 수집 (헬스체크 노이즈 제외)
                if prio in ["Critical", "Error", "Emergency", "Alert"] and len(status["critical_samples"]) < 10:
                    status["critical_samples"].append({
                        "time": event.get("time"),
                        "priority": prio,
                        "rule": rule,
                        "output": event.get("output", "")[:200]
                    })
            except Exception:
                continue
    return status

def check_fail2ban_status():
    status = {
        "new_bans_24h": 0,
        "restore_bans": 0,
        "by_jail": {},
        "recent_bans": []
    }
    
    log_file = "/var/log/fail2ban.log"
    if os.path.exists(log_file):
        cutoff = datetime.now() - timedelta(hours=24)
        try:
            with open(log_file, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    # Line format: 2026-08-19 18:08:32,085 fail2ban.actions [1406]: NOTICE [npm-proxy-attack] Ban 216.24.219.8
                    parts = line.strip().split()
                    if len(parts) >= 8 and "fail2ban.actions" in line:
                        try:
                            dt_str = f"{parts[0]} {parts[1].split(',')[0]}"
                            log_dt = datetime.strptime(dt_str, "%Y-%m-%d %H:%M:%S")
                            if log_dt < cutoff:
                                continue
                        except Exception:
                            pass
                        
                        action_type = "Restore Ban" if "Restore Ban" in line else ("Ban" if "Ban" in line else "")
                        if action_type == "Ban":
                            status["new_bans_24h"] += 1
                        elif action_type == "Restore Ban":
                            status["restore_bans"] += 1
                        
                        # Jail 추출: [sshd] or [npm-proxy-attack]
                        jail = "unknown"
                        for p in parts:
                            if p.startswith("[") and p.endswith("]"):
                                jail = p.strip("[]")
                                break
                        status["by_jail"][jail] = status["by_jail"].get(jail, 0) + 1
                            
                        if action_type == "Ban" and len(status["recent_bans"]) < 8:
                            status["recent_bans"].append(line.strip())
        except Exception as e:
            status["error"] = str(e)
            
    return status

def check_npm_audit():
    status = {}
    dgst_path = "/mnt/dgst/src/dgstv2"
    if not os.path.exists(dgst_path):
        dgst_path = "/mnt/dgst/src/dgst"

    if os.path.exists(dgst_path):
        out, _, _ = run_cmd(f"cd {dgst_path} && npm audit --json", timeout=60)
        try:
            audit_json = json.loads(out)
            metadata = audit_json.get("metadata", {}).get("vulnerabilities", {})
            vulnerabilities = audit_json.get("vulnerabilities", {})
            
            top_vulns = []
            for pkg, info in vulnerabilities.items():
                top_vulns.append({
                    "package": pkg,
                    "severity": info.get("severity"),
                    "isDirect": info.get("isDirect"),
                    "fixAvailable": info.get("fixAvailable")
                })
            
            status = {
                "project_path": dgst_path,
                "total_vulnerabilities": sum(metadata.values()) if metadata else len(top_vulns),
                "summary_by_severity": metadata,
                "vulnerabilities_sample": top_vulns[:8]
            }
        except Exception as e:
            status = {
                "project_path": dgst_path,
                "error": f"Failed to parse npm audit output: {str(e)}",
                "raw_sample": out[:500]
            }
    else:
        status = {"status": "DGST_DIR_NOT_FOUND"}
    
    return status

def check_docker():
    status = {}
    # Running / total containers
    out, _, _ = run_cmd('docker ps -a --format "{{.Names}}\t{{.Image}}\t{{.Status}}"', timeout=20)
    lines = [line.split("\t") for line in out.splitlines() if line.strip()]
    
    running = []
    unhealthy_or_stopped = []
    for item in lines:
        if len(item) == 3:
            name, img, st = item
            c_info = {"name": name, "image": img, "status": st}
            if "Up" in st and "unhealthy" not in st.lower():
                running.append(c_info)
            else:
                unhealthy_or_stopped.append(c_info)
                
    status["total_containers"] = len(lines)
    status["running_count"] = len(running)
    status["issues_count"] = len(unhealthy_or_stopped)
    status["unhealthy_or_stopped"] = unhealthy_or_stopped
    status["running_sample"] = [c["name"] for c in running]
    return status

def check_resource_hogs():
    status = {}
    
    # Top CPU Processes
    cpu_out, _, _ = run_cmd("ps aux --sort=-%cpu | head -n 6", timeout=10)
    cpu_lines = cpu_out.splitlines()
    top_cpu = []
    if len(cpu_lines) > 1:
        for line in cpu_lines[1:]:
            parts = line.split(None, 10)
            if len(parts) >= 11:
                top_cpu.append({
                    "user": parts[0],
                    "pid": parts[1],
                    "cpu_pct": parts[2],
                    "mem_pct": parts[3],
                    "cmd": parts[10][:120]
                })
    status["top_cpu_processes"] = top_cpu

    # Top Memory Processes
    mem_out, _, _ = run_cmd("ps aux --sort=-%mem | head -n 6", timeout=10)
    mem_lines = mem_out.splitlines()
    top_mem = []
    if len(mem_lines) > 1:
        for line in mem_lines[1:]:
            parts = line.split(None, 10)
            if len(parts) >= 11:
                top_mem.append({
                    "user": parts[0],
                    "pid": parts[1],
                    "cpu_pct": parts[2],
                    "mem_pct": parts[3],
                    "cmd": parts[10][:120]
                })
    status["top_mem_processes"] = top_mem

    # System Memory & Disk usage
    free_out, _, _ = run_cmd("free -h", timeout=5)
    df_out, _, _ = run_cmd("df -h / /mnt/dgst", timeout=5)
    status["system_memory"] = free_out
    status["disk_usage"] = df_out

    return status

def main():
    collected_at = datetime.now().isoformat()
    data = {
        "collected_at": collected_at,
        "backups": check_backups(),
        "server_updates": check_server_updates(),
        "system_errors": check_system_errors(),
        "security": {
            "falco": check_falco_alerts(),
            "fail2ban": check_fail2ban_status()
        },
        "npm_audit": check_npm_audit(),
        "docker": check_docker(),
        "resource_usage": check_resource_hogs()
    }
    
    os.makedirs(os.path.dirname(OUTPUT_PATH), exist_ok=True)
    with open(OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        
    print(f"✅ Daily system status (with Falco & Fail2ban metrics) collected and written to {OUTPUT_PATH}")

if __name__ == "__main__":
    main()
