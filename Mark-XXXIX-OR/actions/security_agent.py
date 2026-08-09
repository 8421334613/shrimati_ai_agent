# actions/security_agent.py
# Security & Code Auditor Agent for KANIX AI Base

import os
import re
import sys
from pathlib import Path

def get_base_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).parent
    return Path(__file__).resolve().parent.parent

BASE_DIR = get_base_dir()

# Regex rules for scanning leaks and vulnerabilities
SECURITY_PATTERNS = [
    ("Hardcoded API Key / Secret", r"(?i)(api[_\-]?key|secret[_\-]?key|access[_\-]?token|auth[_\-]?token)\s*=\s*['\"][A-Za-z0-9_\-]{16,}['\"]", "HIGH"),
    ("Google API Key Leak", r"AIzaSy[A-Za-z0-9_\-]{33}", "HIGH"),
    ("OpenAI / OpenRouter API Key Leak", r"sk-(or-v1-)?[A-Za-z0-9]{32,}", "HIGH"),
    ("AWS Access Key", r"AKIA[0-9A-Z]{16}", "HIGH"),
    ("Private Key Header", r"-----BEGIN (RSA|EC|OPENSSH|PRIVATE) KEY-----", "HIGH"),
    ("Hardcoded Password", r"(?i)(password|passwd|pwd)\s*=\s*['\"][^'\"]{4,}['\"]", "MEDIUM"),
    ("Unsafe Dynamic Code Execution (eval/exec)", r"\b(eval|exec)\s*\(", "MEDIUM"),
    ("Hardcoded Database URL", r"(postgres|mysql|mongodb|redis):\/\/[^:]+:[^@]+@", "HIGH"),
]

SKIP_DIRS = {".venv", "venv", "__pycache__", ".git", "node_modules", ".idea", ".vscode", "dist", "build"}
ALLOWED_EXTENSIONS = {".py", ".json", ".js", ".ts", ".html", ".css", ".env", ".yaml", ".yml", ".ini"}

def security_agent(parameters: dict, player=None, speak=None) -> str:
    """
    Scans codebase or specified directory for security risks and credential leaks.

    Parameters:
        target_path (str, optional): Target directory to scan (default: project root)
        max_files (int, optional): Max files to scan (default: 300)
    """
    params = parameters or {}
    raw_path = params.get("target_path", "").strip()
    max_files = int(params.get("max_files", 300))

    target_dir = Path(raw_path) if raw_path else BASE_DIR
    if not target_dir.exists():
        return f"Target directory not found: {target_dir}"

    print(f"[SecurityAgent] 🛡️ Starting audit scan on: {target_dir}")
    if player:
        player.write_log(f"[SecurityAgent] 🛡️ Scanning {target_dir.name}...")

    findings = []
    scanned_count = 0

    for root, dirs, files in os.walk(target_dir):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            file_path = Path(root) / f
            if file_path.suffix.lower() not in ALLOWED_EXTENSIONS:
                continue

            # Don't flag config/api_keys.json template unless hardcoded credentials are found outside keys
            is_config_json = (file_path.name == "api_keys.json")

            scanned_count += 1
            if scanned_count > max_files:
                break

            try:
                content = file_path.read_text(encoding="utf-8", errors="ignore")
                lines = content.splitlines()

                for line_idx, line in enumerate(lines, 1):
                    # Ignore lines with obvious placeholders
                    if "YOUR_" in line or "EXAMPLE_" in line or "<" in line:
                        continue

                    for rule_name, pattern, severity in SECURITY_PATTERNS:
                        if re.search(pattern, line):
                            # Skip standard api_keys.json config file reads
                            if is_config_json and "api_key" in line and severity != "HIGH":
                                continue
                            rel_path = file_path.relative_to(target_dir) if file_path.is_relative_to(target_dir) else file_path.name
                            findings.append({
                                "file": str(rel_path),
                                "line": line_idx,
                                "rule": rule_name,
                                "severity": severity,
                                "snippet": line.strip()[:80]
                            })
            except Exception as e:
                print(f"[SecurityAgent] Error reading {file_path}: {e}")

    summary_msg = f"Audit complete. Scanned {scanned_count} files. Found {len(findings)} potential security items."
    print(f"[SecurityAgent] ✅ {summary_msg}")
    if player:
        player.write_log(f"[SecurityAgent] ✅ {summary_msg}")

    if findings:
        report_lines = [f"🛡️ Security Audit Report for {target_dir.name}:", summary_msg, ""]
        high_count = sum(1 for item in findings if item['severity'] == 'HIGH')
        med_count = sum(1 for item in findings if item['severity'] == 'MEDIUM')
        report_lines.append(f"Severity Summary: 🚨 HIGH ({high_count}) | ⚠️ MEDIUM ({med_count})")
        report_lines.append("\nDetailed Findings:")
        for idx, item in enumerate(findings[:10], 1):
            report_lines.append(
                f"[{idx}] [{item['severity']}] {item['rule']} -> {item['file']}:L{item['line']}\n"
                f"    Snippet: {item['snippet']}"
            )
        if len(findings) > 10:
            report_lines.append(f"\n... and {len(findings) - 10} more items.")

        report = "\n".join(report_lines)
        if speak:
            speak(f"Sir, security audit complete. Found {high_count} high severity and {med_count} medium items.")
        return report
    else:
        clean_msg = f"🛡️ Security Audit Clean: No high-risk leaks found across {scanned_count} files."
        if speak:
            speak("Sir, security audit is complete. Your codebase is clean.")
        return clean_msg
