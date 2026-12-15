"""打包源代码、真实数据、离线 Git bundle 和报告；不打包虚拟环境。"""
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    validation = json.loads((ROOT / "reports/validation.json").read_text(encoding="utf-8"))
    if validation["project_tests_exit_code"] or validation["target_tests_exit_code"]:
        raise RuntimeError("验证未通过，不能生成交付包")
    required = ["reports/final_report.html", "notebooks/研究过程.ipynb", "upstream/more-itertools.bundle", "requirements.lock.txt"]
    if not all((ROOT / path).is_file() for path in required):
        raise FileNotFoundError("交付文件不完整")
    destination = ROOT.parent / "more-itertools-完整大作业.zip"
    folders = {"osslab", "docs", "data", "evidence", "reports", "notebooks", "tests", "vendor", "submission"}
    with zipfile.ZipFile(destination, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(ROOT.rglob("*")):
            relative = path.relative_to(ROOT)
            if not path.is_file() or any(p in {".venv", ".git", "__pycache__", "_runs"} for p in relative.parts):
                continue
            include = len(relative.parts) == 1 or relative.parts[0] in folders or relative.as_posix() == "upstream/more-itertools.bundle"
            if include:
                archive.write(path, "more_itertools_analysis/" + relative.as_posix())
        archive.write(ROOT / "upstream/more-itertools/LICENSE", "more_itertools_analysis/upstream/more-itertools-LICENSE.txt")
    with zipfile.ZipFile(destination) as archive:
        bad = archive.testzip()
        if bad:
            raise ValueError("压缩包校验失败: " + bad)
        print(f"{destination}\n文件数：{len(archive.namelist())}；字节数：{destination.stat().st_size}")


if __name__ == "__main__":
    main()
