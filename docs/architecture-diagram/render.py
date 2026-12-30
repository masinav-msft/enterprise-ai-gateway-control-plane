"""Render the diagrams to PNG (2x and 1x) and single-page PDF using Playwright Chromium.

  architecture.html            -> Enterprise_AI_Gateway_Architecture*                 (hands-on POC version)
  reference_architecture.html  -> Enterprise_AI_Control_Plane_Reference_Architecture*  (public, POC-neutral)
"""
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
JOBS = [("architecture.html", "Enterprise_AI_Gateway_Architecture", 2400, 1500),
        ("reference_architecture.html", "Enterprise_AI_Control_Plane_Reference_Architecture", 2400, 1590)]

with sync_playwright() as p:
    b = p.chromium.launch()
    for src, base, W, H in JOBS:
        for scale, suffix in ((2, ""), (1, "_1x")):
            pg = b.new_page(viewport={"width": W, "height": H}, device_scale_factor=scale)
            pg.goto((HERE / src).as_uri())
            pg.wait_for_load_state("networkidle")
            pg.wait_for_timeout(500)
            pg.locator("#canvas").screenshot(path=str(HERE / f"{base}{suffix}.png"))
            if scale == 1:
                pg.pdf(path=str(HERE / f"{base}.pdf"), width=f"{W}px", height=f"{H}px", print_background=True,
                       margin={"top": "0", "right": "0", "bottom": "0", "left": "0"})
            pg.close()
    b.close()
print("rendered")
