#!/usr/bin/env python3
"""
Render architecture HTML diagrams to PNG images using Playwright.
Academic paper style — clean, print-ready output.
"""
import os, sys
from pathlib import Path

OUT = Path(__file__).resolve().parent

FILES = {
    "html-sources/fig19_system_architecture_v5.html":   "fig19_system_architecture.png",
    "html-sources/fig27_technology_stack_v5.html":       "fig27_technology_stack.png",
    "html-sources/fig29_deployment_architecture_v5.html": "fig29_deployment_architecture.png",
    "html-sources/fig30_end_to_end_pipeline_v5.html":    "fig30_end_to_end_pipeline.png",
}

# Large viewport for high-quality capture
VIEWPORT = {"width": 1400, "height": 1200}


def render_one(html_path: Path, png_path: Path, viewport: dict):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport=viewport, device_scale_factor=2)
        page.goto(f"file:///{html_path.as_posix()}", wait_until="networkidle")
        # Give fonts a moment to load
        page.wait_for_timeout(800)

        # Get the diagram wrapper element and clip to it
        el = page.locator(".diagram")
        if el.count() > 0:
            box = el.bounding_box()
            if box:
                page.screenshot(path=str(png_path), clip=box, omit_background=False)
            else:
                page.screenshot(path=str(png_path), full_page=True)
        else:
            page.screenshot(path=str(png_path), full_page=True)

        browser.close()
    print(f"  [OK] {png_path.name}")


def main():
    print("Rendering architecture diagrams (academic/paper style)...\n")

    # Render only files that exist
    rendered = 0
    for html_name, png_name in FILES.items():
        html_path = OUT / html_name
        png_path = OUT / png_name
        if html_path.exists():
            print(f"  Rendering: {html_name}  →  {png_name}")
            try:
                render_one(html_path, png_path, VIEWPORT)
                rendered += 1
            except Exception as e:
                print(f"  [FAIL] {html_name}: {e}")
        else:
            print(f"  [SKIP] {html_name} — not found")

    print(f"\nDone. {rendered} diagram(s) rendered.")
    print(f"Output: {OUT}")


if __name__ == "__main__":
    main()
