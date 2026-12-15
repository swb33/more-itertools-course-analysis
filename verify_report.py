"""无头浏览器验证报告图片、锚点和手机宽度；仅 QA 依赖 Playwright。"""
import json
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent


def main():
    errors = []
    with sync_playwright() as p:
        executable = ROOT / ".browsers/chrome-win/chrome.exe"
        if executable.exists():
            browser = p.chromium.launch(headless=True, executable_path=str(executable))
        else:
            browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1440, "height": 1080}, device_scale_factor=1)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto((ROOT / "reports/final_report.html").as_uri(), wait_until="networkidle")
        page.locator("img").evaluate_all("imgs => imgs.forEach(img => img.loading = 'eager')")
        page.wait_for_function("Array.from(document.images).every(i => i.complete && i.naturalWidth > 0)")
        heading = page.locator("h1").inner_text()
        assert "more-itertools" in heading
        assert page.locator("section").count() >= 8
        page.screenshot(path=str(ROOT / "reports/report_desktop.png"), full_page=False)
        page.locator('nav a[href="#cases"]').click()
        page.wait_for_function("location.hash === '#cases'")
        page.locator("#cases").screenshot(path=str(ROOT / "reports/report_case.png"))
        desktop_images = page.locator("img").count()
        page.set_viewport_size({"width": 390, "height": 844})
        page.goto((ROOT / "reports/final_report.html").as_uri(), wait_until="networkidle")
        page.screenshot(path=str(ROOT / "reports/report_mobile.png"), full_page=False)
        overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth")
        assert not overflow, "手机宽度存在整页横向溢出"
        assert not errors, errors
        browser.close()
    result = {"desktop_width": 1440, "mobile_width": 390, "image_count": desktop_images,
              "all_images_loaded": True, "anchor_navigation": True,
              "mobile_page_overflow": overflow, "page_errors": errors}
    (ROOT / "reports/browser_validation.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
