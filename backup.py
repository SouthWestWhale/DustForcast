"""Copy committed data only. Pin the configured folder, never sync/delete."""
import json
import re
import subprocess
import zipfile
from tempfile import TemporaryDirectory
from hashlib import sha256

from observations import ARCHIVE, ROOT, atomic, encode, now

FOLDER_FILE = ROOT / "local" / "drive-folder.txt"
FOLDER_ID = FOLDER_FILE.read_text(encoding="ascii").strip() if FOLDER_FILE.exists() else ""
RECEIPT = ROOT / "local" / "drive.json"


def inventory():
    result = {}
    for path in sorted(ARCHIVE.glob("????-??/*.record.json")):
        raw = path.read_bytes()
        record = json.loads(raw)
        stem = path.name.removesuffix(".record.json")
        if not re.fullmatch(r"[0-9a-zA-Z_-]+", stem):
            raise ValueError("Invalid record name")
        result[path.relative_to(ARCHIVE).as_posix()] = sha256(raw).hexdigest()
        for suffix, asset in record["files"].items():
            if not re.fullmatch(r"[a-zA-Z0-9_.-]+", suffix):
                raise ValueError("Invalid file extension")
            target = path.with_name(stem + "." + suffix)
            if (not target.resolve().is_relative_to(ARCHIVE.resolve()) or target.is_symlink()
                    or target.relative_to(ROOT).as_posix() != asset["path"]):
                raise ValueError("Invalid asset path")
            result[target.relative_to(ARCHIVE).as_posix()] = asset["sha256"]
    return result


def receipt():
    if RECEIPT.exists():
        previous = json.loads(RECEIPT.read_bytes())
        if previous.get("folder") == FOLDER_ID:
            return previous
    return {"folder": FOLDER_ID, "verified": {}}


def upload(directory, paths):
    if not re.fullmatch(r"[A-Za-z0-9_-]+", FOLDER_ID):
        raise ValueError("Set a Drive folder ID in local/drive-folder.txt before uploading.")
    for command, flags in [("copy", ["--checksum", "--immutable", "--transfers", "6"]),
                           ("check", ["--one-way"])]:
        args = ["rclone", command, str(directory), "gdrive:", "--drive-root-folder-id", FOLDER_ID,
                "--files-from-raw", "-", "--retries", "2", "--log-level", "ERROR", *flags]
        subprocess.run(args, input="\n".join(paths) + "\n", text=True, check=True, timeout=1200)


def backup():
    previous = receipt()
    batch = {p: h for p, h in inventory().items() if previous["verified"].get(p) != h}
    if not batch:
        return 0
    for path, digest in batch.items():
        if sha256((ARCHIVE / path).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Checksum mismatch on disk: {path}")
    print("Verifying Drive batch of", len(batch), "files", flush=True)
    if len(batch) > 100:
        # One immutable ZIP per month for large imports. Regular polls copy files directly.
        with TemporaryDirectory(dir=ROOT) as tmp:
            bundles = {}
            for month in sorted({p[:7] for p in batch}):
                members = sorted(p for p in batch if p.startswith(month))
                token = sha256(encode([(p, batch[p]) for p in members])).hexdigest()[:12]
                name = f"{month}/history-{token}.zip"
                target = ROOT / tmp / name
                target.parent.mkdir(exist_ok=True)
                with zipfile.ZipFile(target, "w") as archive:
                    for p in members:
                        archive.writestr(zipfile.ZipInfo(p), (ARCHIVE / p).read_bytes())
                bundles[name] = members
            upload(tmp, bundles)
            previous.setdefault("bundles", {}).update(bundles)
    else:
        upload(ARCHIVE, batch)
    previous["verified"].update(batch)
    previous["checked"] = now()
    atomic(RECEIPT, encode(previous))
    return len(batch)


if __name__ == "__main__":
    print("New files verified", backup())
