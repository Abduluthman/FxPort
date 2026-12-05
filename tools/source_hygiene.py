"""Check exportable working files without printing credentials or identity paths."""
import argparse
import ast
import fnmatch
import json
from pathlib import Path
import re
import subprocess

SECRET_FIELDS = {"SECRET_KEY", "JWT_SECRET_KEY", "KYC_ENCRYPTION_KEY", "BACKUP_ENCRYPTION_KEY", "PAYSTACK_SECRET_KEY", "STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"}
PAYMENT_KEY = re.compile(r"(?<![\w])(?:sk_(?:test|live)_|whsec_)[A-Za-z0-9]{24,}(?![\w])")
TEXT_SUFFIXES = {".py", ".md", ".json", ".toml", ".txt", ".in", ".yaml", ".yml", ".example", ".html", ".js", ".css", ".jinja", ".jinja2", ".j2", ".cfg", ".ini", ".sql", ".mako"}


def private_path(relative):
    path = Path(relative)
    if path.parts and path.parts[0].lower() in {"uploads", "instance", "backups", "recovery", "secrets", ".playwright-cli"}:
        return True
    if path.name == ".env.example":
        return False
    return path.name == ".env" or path.name.startswith(".env.") or any(fnmatch.fnmatch(path.name.lower(), p) for p in ("*.db", "*.db-*", "*.sqlite", "*.sqlite-*", "*.sqlite3", "*.sqlite3-*", "*.dpapi", "*.fxpvault", "*.fxpbak", "*.pfx", "*.p12"))


def _fixture_value(relative, value):
    return relative.replace("\\", "/").startswith("tests/") and (
        value.startswith(("synthetic-", "sk_test_synthetic", "sk_live_synthetic", "whsec_synthetic"))
        or value in {"sk_test_fxp005_synthetic", "whsec_fxp005_synthetic", "short-secret", "invalid-private-value"}
    )


def credential_fields(relative, text):
    """Return categories/names only. Never return matched values or value hashes."""
    fields = set()
    if PAYMENT_KEY.search(text):
        fields.add("payment_provider_key")
    def literal(name, value):
        if name in SECRET_FIELDS and isinstance(value, str) and value.strip() and not _fixture_value(relative, value):
            fields.add(name)
    if relative.endswith(".py"):
        try:
            tree = ast.parse(text)
        except SyntaxError:
            return fields | {"unparseable_python"}
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        literal(target.id, node.value.value)
                    elif isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant):
                        literal(target.slice.value, node.value.value)
            elif isinstance(node, ast.Dict):
                for key, value in zip(node.keys, node.values):
                    if isinstance(key, ast.Constant) and isinstance(value, ast.Constant):
                        literal(key.value, value.value)
    elif Path(relative).name.startswith(".env"):
        for line in text.splitlines():
            name, separator, value = line.partition("=")
            if separator:
                literal(name.strip(), value.strip().strip("\"'"))
    elif relative.endswith(".json"):
        try:
            data = json.loads(text)
        except ValueError:
            return fields
        def visit(value):
            if isinstance(value, dict):
                for name, child in value.items():
                    literal(name, child)
                    visit(child)
            elif isinstance(value, list):
                for child in value:
                    visit(child)
        visit(data)
    return fields


def check(root):
    command = subprocess.run(["git", "-C", str(root), "ls-files", "--cached", "--others", "--exclude-standard", "-z"], capture_output=True, check=True)
    candidates = sorted(set(p for p in command.stdout.decode().split("\0") if p))
    findings = []
    scanned = 0
    for relative in candidates:
        if private_path(relative):
            findings.append({"category": "private_runtime_file", "path": "[private path redacted]"})
            continue
        path = root / relative
        if not path.is_file():
            continue
        if path.is_symlink() or not path.resolve().is_relative_to(root.resolve()):
            findings.append({"category": "external_or_linked_file", "path": relative})
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        try:
            text = path.read_text(encoding="utf-8-sig")
        except UnicodeDecodeError:
            findings.append({"category": "unreadable_source_text", "path": relative})
            continue
        scanned += 1
        for field in sorted(credential_fields(relative, text)):
            findings.append({"category": "credential_or_source_issue", "path": relative, "field": field})
    return {"scope": "Current working files selected by Git tracking/ignore rules; not index blob contents or historical commits", "status": "pass" if not findings else "fail", "source_text_files_scanned": scanned, "findings": findings}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = parser.parse_args()
    result = check(args.root.resolve())
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["status"] == "pass" else 1)
