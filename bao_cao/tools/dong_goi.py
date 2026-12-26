"""Tạo nop_bai/ gồm thư mục báo cáo (4 file Word, PDF, slide), thư mục code sạch và bản zip của cả hai.

    python bao_cao/tools/dong_goi.py

Chỉ lấy file đã được Git theo dõi (hoặc file mới chưa bị .gitignore), nên .env,
db.sqlite3 và .venv không bao giờ lọt vào bản nộp.
"""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TARGET = ROOT / "nop_bai"
OUT = Path(tempfile.mkdtemp(prefix="nop_bai_"))  # dựng ở thư mục tạm, xong mới chép sang nop_bai/
REPORT = OUT / "Nhom05_Bao_cao"
CODE = OUT / "Nhom05_Code"

SUBMIT_FILES = [
    "Nhom05_Bao_cao.docx", "Nhom05_Bao_cao.pdf",
    "Nhom05_Slide.pptx", "Nhom05_Slide.pdf",
]
CODE_DIRS = ("apps/", "artifacts/", "config/", "core/", "data/", "postman/", "scripts/", "tests/")
CODE_FILES = {
    ".env.example", ".gitignore", "Dockerfile", "README.md", "docker-compose.yml",
    "manage.py", "pytest.ini", "requirements.txt", "requirements-research.txt",
    "docs/api_contract.md", "docs/auth_iam.md",
    "docs/seed_data_guide.md", "docs/ml_risk_berka_model_card.md",
}
FORBIDDEN = re.compile(r"(^|/)(\.env|\.venv|\.git|__pycache__|~\$[^/]*|[^/]*\.sqlite3)(/|$)")


def tracked_files():
    raw = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, check=True, capture_output=True,
    ).stdout.decode("utf-8")
    return sorted({name for name in raw.split("\0") if name and (ROOT / name).is_file()})


def copy(source: Path, target: Path):
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, target)


def clean_readme():
    """Bỏ các dòng README nhắc tới file không có trong bản nộp."""
    path = CODE / "README.md"
    text = path.read_text(encoding="utf-8").replace("\r\n", "\n")
    text, dropped = re.subn(r"├── \.github/\n.*?(?=├── Dockerfile)", "", text, flags=re.S)
    assert dropped == 1, "Cây thư mục trong README đã đổi, cần sửa clean_readme()"
    text = re.sub(r"^- \[Đọc code và luyện bảo vệ API\].*\n", "", text, flags=re.M)
    text = text.replace(
        "[docs/analytics_engine_explained.md](docs/analytics_engine_explained.md)",
        "mục 3.4 của báo cáo",
    )
    text = re.sub(r"^├── \.env  .*\n", "├── .env.example                    # Mẫu cấu hình kết nối PostgreSQL 16\n", text, flags=re.M)
    text = re.sub(r"^├── docs/ .*\n", "├── docs/                           # Quy ước API, xác thực, dữ liệu mẫu, mô hình & sơ đồ\n", text, flags=re.M)
    path.write_text(text, encoding="utf-8", newline="\n")


def broken_links():
    found = []
    for page in CODE.rglob("*.md"):
        for target in re.findall(r"\]\(([^)#]+)", page.read_text(encoding="utf-8")):
            if not re.match(r"[a-z]+:", target) and not (page.parent / target).exists():
                found.append(f"{page.relative_to(CODE)} -> {target}")
    return found


def publish():
    """Chép kết quả sang nop_bai/. File đang mở trong Word thì bỏ qua và báo tên, không làm hỏng các file khác."""
    fresh = {p.relative_to(OUT) for p in OUT.rglob("*") if p.is_file()}
    locked = []
    if TARGET.exists():
        for old in [p for p in TARGET.rglob("*") if p.is_file() and p.relative_to(TARGET) not in fresh]:
            try:
                old.unlink()
            except PermissionError:
                locked.append(old.name)
    for name in sorted(fresh):
        try:
            copy(OUT / name, TARGET / name)
        except PermissionError:
            locked.append(str(name))
    for folder in sorted((p for p in TARGET.rglob("*") if p.is_dir()), reverse=True):
        if not any(folder.iterdir()):
            folder.rmdir()
    shutil.rmtree(OUT)
    if locked:
        sys.exit(f"CHƯA CẬP NHẬT vì đang mở: {locked}. Đóng file rồi chạy lại.")


def main():
    for name in SUBMIT_FILES:
        copy(ROOT / "bao_cao" / name, REPORT / name)
    for name in tracked_files():
        if name in CODE_FILES or name.startswith(CODE_DIRS):
            copy(ROOT / name, CODE / name)
    for image in sorted((ROOT / "bao_cao" / "diagrams").glob("*.png")):
        copy(image, CODE / "docs" / "diagrams" / image.name)
    clean_readme()

    packed = [p for p in CODE.rglob("*") if p.is_file()]
    leaked = [str(p.relative_to(CODE)) for p in packed if FORBIDDEN.search(p.relative_to(CODE).as_posix())]
    links = broken_links()
    if leaked or links:
        sys.exit(f"DỪNG. File không được nộp: {leaked}\nLiên kết hỏng: {links}")

    for folder in (REPORT, CODE):
        files = [p for p in folder.rglob("*") if p.is_file()]
        size = sum(p.stat().st_size for p in files) / 1024 / 1024
        archive = Path(shutil.make_archive(str(folder), "zip", OUT, folder.name))
        print(f"{archive.name}: {len(files)} file, {size:.1f} MB, nén còn {archive.stat().st_size / 1024 / 1024:.1f} MB")
    publish()


if __name__ == "__main__":
    main()
