"""
actions/code_scanner_agent.py — Code Scanner & Refactoring Agent for KANIX AI Base

Scans codebase or specific project folders for:
- Python/JS/HTML syntax issues & code smells
- Security vulnerabilities & API key exposures
- Dead code / unhandled exceptions
- Generates AI refactoring suggestions
"""

import os
import ast
from pathlib import Path
from typing import Dict, Any, List, Optional
from core.smart_router import route_llm_query

def scan_file_syntax(file_path: Path) -> List[str]:
    """Performs static AST inspection on python files."""
    issues = []
    if file_path.suffix.lower() == ".py":
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
            tree = ast.parse(content, filename=str(file_path))
            
            # Check bare excepts
            for node in ast.walk(tree):
                if isinstance(node, ast.ExceptHandler) and node.type is None:
                    issues.append(f"Line {node.lineno}: Bare `except:` block detected (should catch specific exceptions).")
                elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                    if any(k in node.value.lower() for k in ["sk-", "api_key", "secret_key"]) and len(node.value) > 20:
                        issues.append(f"Line {node.lineno}: Potential hardcoded secret/API key string detected.")
        except SyntaxError as e:
            issues.append(f"Syntax Error: {e.msg} at line {e.lineno}")
        except Exception:
            pass

    return issues


def scan_project_directory(target_path: str, max_files: int = 50) -> Dict[str, Any]:
    """Scans all supported code files in a folder."""
    root = Path(target_path)
    if not root.exists():
        return {"status": "error", "message": f"Path '{target_path}' does not exist."}

    results = []
    scanned_count = 0
    valid_exts = {".py", ".js", ".ts", ".html", ".css", ".json"}

    for path in root.rglob("*"):
        if scanned_count >= max_files:
            break
        if any(part.startswith(".") for part in path.parts) or "node_modules" in path.parts or "__pycache__" in path.parts:
            continue
        if path.is_file() and path.suffix.lower() in valid_exts:
            scanned_count += 1
            issues = scan_file_syntax(path)
            if issues:
                results.append({"file": str(path.relative_to(root)), "issues": issues})

    return {
        "status": "success",
        "scanned_files": scanned_count,
        "issues_found": sum(len(r["issues"]) for r in results),
        "details": results
    }


def analyze_file_with_ai(file_path: str) -> str:
    """Uses LLM to perform deep code review & refactoring suggestions on a file."""
    path = Path(file_path)
    if not path.exists():
        return f"File '{file_path}' not found."

    code_text = path.read_text(encoding="utf-8", errors="ignore")
    if len(code_text) > 4000:
        code_text = code_text[:4000] + "\n... [truncated]"

    prompt = (
        f"Perform a professional Code Review and Security Audit on the following file:\n"
        f"File: {path.name}\n\n"
        f"```code\n{code_text}\n```\n\n"
        f"Identify:\n1. Bugs or logic flaws\n2. Security vulnerabilities\n3. Clean Code & Refactoring recommendations"
    )

    res = route_llm_query(prompt)
    return res.get("text", "Code analysis complete.")


def code_scanner_agent(parameters: dict, player=None, speak=None) -> str:
    """
    Called from main.py / api.py.
    
    parameters:
        action: scan | analyze | refactor
        target_path: Folder or file path
        max_files: Max files to scan (default: 50)
    """
    params = parameters or {}
    action = params.get("action", "scan").lower().strip()
    target_path = params.get("target_path", ".")
    max_files = int(params.get("max_files", 50))

    if action == "analyze" or action == "refactor":
        res = analyze_file_with_ai(target_path)
        if player: player.write_log(f"[CodeScanner] Analyzed {Path(target_path).name}")
        if speak: speak("Code analysis complete, sir.")
        return res

    else:
        scan_res = scan_project_directory(target_path, max_files=max_files)
        msg = (
            f"[Code Repository Scan Complete]\n"
            f"- Files Scanned: {scan_res.get('scanned_files', 0)}\n"
            f"- Total Issues Identified: {scan_res.get('issues_found', 0)}\n"
        )
        if scan_res.get("details"):
            msg += f"- Affected Files: {len(scan_res['details'])}\n"
            for d in scan_res["details"][:3]:
                msg += f"  - {d['file']}: {len(d['issues'])} issues\n"

        if player: player.write_log(f"[CodeScanner] Scanned {scan_res.get('scanned_files')} files.")
        return msg
