import os
import sys
import json
import time
import asyncio
from pathlib import Path
from playwright.async_api import async_playwright

SCREENSHOT_DIR = Path("/root/.openclaw/workspace/projects/surfshark-proxy-studio/artifacts/visual_qa")
SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

VIEWPORTS = {
    "mobile_375": {"width": 375, "height": 812},
    "mobile_390": {"width": 390, "height": 844},
    "tablet_768": {"width": 768, "height": 1024},
    "laptop_1024": {"width": 1024, "height": 768},
    "desktop_1440": {"width": 1440, "height": 900},
    "desktop_1920": {"width": 1920, "height": 1080},
}

BASE_URL = "http://127.0.0.1:8808/studio"

async def run_audit():
    results = {
        "console_errors": [],
        "console_warnings": [],
        "failed_requests": [],
        "screenshots": [],
        "viewports_tested": {},
        "interactions_tested": {},
        "layout_metrics": {},
        "badge_metrics": {},
        "typography_metrics": {},
    }

    async with async_playwright() as p:
        executable_path = "/root/.cache/ms-playwright/chromium-1234/chrome-linux64/chrome"
        if not Path(executable_path).exists():
            executable_path = "/root/.cache/ms-playwright/chromium_headless_shell-1234/chrome-headless-shell-linux64/chrome-headless-shell"
        browser = await p.chromium.launch(headless=True, executable_path=executable_path)
        
        # 1. Test Viewports & Visual Correctness
        for vp_name, vp_size in VIEWPORTS.items():
            print(f"Testing Viewport: {vp_name} ({vp_size['width']}x{vp_size['height']})...")
            context = await browser.new_context(
                viewport=vp_size,
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
            )
            page = await context.new_page()
            
            # Catch console and request events
            page.on("console", lambda msg: results["console_errors"].append(f"[{vp_name}] {msg.type}: {msg.text}") if msg.type in ["error"] else None)
            page.on("pageerror", lambda err: results["console_errors"].append(f"[{vp_name}] Uncaught error: {err}"))
            page.on("requestfailed", lambda req: results["failed_requests"].append(f"[{vp_name}] {req.method} {req.url}: {req.failure}"))
            
            await page.goto(BASE_URL, wait_until="networkidle")
            await page.wait_for_timeout(1000)

            # Check horizontal overflow
            scroll_width = await page.evaluate("() => document.documentElement.scrollWidth")
            client_width = await page.evaluate("() => document.documentElement.clientWidth")
            has_overflow = scroll_width > client_width
            
            ss_path = str(SCREENSHOT_DIR / f"{vp_name}_default.png")
            await page.screenshot(path=ss_path, full_page=True)
            results["screenshots"].append(ss_path)
            
            results["viewports_tested"][vp_name] = {
                "viewport": vp_size,
                "scroll_width": scroll_width,
                "client_width": client_width,
                "has_horizontal_overflow": has_overflow,
                "screenshot": ss_path,
            }
            await context.close()

        # 2. Comprehensive Interaction & Art Direction Testing on Desktop (1440x900)
        context = await browser.new_context(viewport={"width": 1440, "height": 900})
        page = await context.new_page()
        page.on("console", lambda msg: results["console_errors"].append(f"[interaction] {msg.type}: {msg.text}") if msg.type == "error" else None)
        page.on("pageerror", lambda err: results["console_errors"].append(f"[interaction] Uncaught error: {err}"))
        
        await page.goto(BASE_URL, wait_until="networkidle")
        await page.wait_for_timeout(1000)

        # Telemetry Ribbon Checks
        telemetry_data = await page.evaluate("""() => {
            return {
                total: document.getElementById('stat-total-nodes')?.innerText,
                active: document.getElementById('stat-active-nodes')?.innerText,
                physical: document.getElementById('stat-physical-nodes')?.innerText,
                virtual: document.getElementById('stat-virtual-nodes')?.innerText,
                avg_latency: document.getElementById('stat-avg-latency')?.innerText,
                health_score: document.getElementById('stat-health-score')?.innerText,
                pool_state: document.getElementById('pool-state-text')?.innerText,
                safe_start: document.getElementById('safe-start-state')?.innerText
            };
        }""")
        results["interactions_tested"]["telemetry_ribbon"] = telemetry_data

        # Test Physical & Virtual Badges Contrast and CSS
        badge_styles = await page.evaluate("""() => {
            const physicalBadge = document.querySelector('.badge-physical');
            const virtualBadge = document.querySelector('.badge-virtual');
            const getProps = (el) => {
                if (!el) return null;
                const cs = window.getComputedStyle(el);
                return {
                    color: cs.color,
                    backgroundColor: cs.backgroundColor,
                    borderColor: cs.borderColor,
                    borderRadius: cs.borderRadius,
                    fontFamily: cs.fontFamily,
                    fontSize: cs.fontSize,
                    fontWeight: cs.fontWeight,
                    letterSpacing: cs.letterSpacing,
                    textTransform: cs.textTransform
                };
            };
            return {
                physical: getProps(physicalBadge),
                virtual: getProps(virtualBadge)
            };
        }""")
        results["badge_metrics"] = badge_styles

        # Typography Metrics
        typo_styles = await page.evaluate("""() => {
            const brandTitle = document.querySelector('.brand-title');
            const chipVal = document.querySelector('.chip-val');
            const cardTitle = document.querySelector('.card-node-id');
            const getProps = (el) => {
                if (!el) return null;
                const cs = window.getComputedStyle(el);
                return {
                    fontFamily: cs.fontFamily,
                    fontSize: cs.fontSize,
                    fontWeight: cs.fontWeight,
                    fontVariantNumeric: cs.fontVariantNumeric,
                    letterSpacing: cs.letterSpacing
                };
            };
            return {
                brand: getProps(brandTitle),
                telemetry_num: getProps(chipVal),
                card_title: getProps(cardTitle)
            };
        }""")
        results["typography_metrics"] = typo_styles

        # Interaction Test: Filter Server Type Pill: PHYSICAL
        print("Testing Segmented Pill Filter -> PHYSICAL...")
        await page.click("[data-testid='tab-type-physical']")
        await page.wait_for_timeout(400)
        card_count_phys = await page.evaluate("() => document.querySelectorAll('#node-grid-view .node-card').length")
        ss_phys = str(SCREENSHOT_DIR / "interaction_filter_physical.png")
        await page.screenshot(path=ss_phys)
        results["interactions_tested"]["filter_physical"] = {
            "card_count": card_count_phys,
            "screenshot": ss_phys
        }

        # Interaction Test: Filter Server Type Pill: VIRTUAL
        print("Testing Segmented Pill Filter -> VIRTUAL...")
        await page.click("[data-testid='tab-type-virtual']")
        await page.wait_for_timeout(400)
        card_count_virt = await page.evaluate("() => document.querySelectorAll('#node-grid-view .node-card').length")
        ss_virt = str(SCREENSHOT_DIR / "interaction_filter_virtual.png")
        await page.screenshot(path=ss_virt)
        results["interactions_tested"]["filter_virtual"] = {
            "card_count": card_count_virt,
            "screenshot": ss_virt
        }

        # Reset Filter Pill: ALL
        await page.click("[data-testid='tab-type-all']")
        await page.wait_for_timeout(400)
        card_count_all = await page.evaluate("() => document.querySelectorAll('#node-grid-view .node-card').length")
        results["interactions_tested"]["filter_all"] = {"card_count": card_count_all}

        # Search Omnibox Filter
        print("Testing Search Omnibox Filter...")
        await page.fill("#filter-search-input", "node-01")
        await page.wait_for_timeout(400)
        search_count = await page.evaluate("() => document.querySelectorAll('#node-grid-view .node-card').length")
        ss_search = str(SCREENSHOT_DIR / "interaction_search_node01.png")
        await page.screenshot(path=ss_search)
        results["interactions_tested"]["search_filter"] = {
            "query": "node-01",
            "matched_cards": search_count,
            "screenshot": ss_search
        }
        await page.click("#btn-clear-search")
        await page.wait_for_timeout(300)

        # Risk Slider Filter
        print("Testing Max Risk Slider Filter...")
        await page.evaluate("""() => {
            const slider = document.getElementById('filter-risk-slider');
            slider.value = 10;
            slider.dispatchEvent(new Event('input'));
        }""")
        await page.wait_for_timeout(400)
        risk_filtered_count = await page.evaluate("() => document.querySelectorAll('#node-grid-view .node-card').length")
        ss_risk = str(SCREENSHOT_DIR / "interaction_risk_slider_10.png")
        await page.screenshot(path=ss_risk)
        results["interactions_tested"]["risk_slider"] = {
            "max_risk": 10,
            "matched_cards": risk_filtered_count,
            "screenshot": ss_risk
        }
        # Reset risk slider
        await page.evaluate("""() => {
            const slider = document.getElementById('filter-risk-slider');
            slider.value = 100;
            slider.dispatchEvent(new Event('input'));
        }""")
        await page.wait_for_timeout(300)

        # View Mode Toggle: Table View
        print("Testing Switch to Dense Table View...")
        await page.click("[data-testid='btn-view-table']")
        await page.wait_for_timeout(400)
        table_rows_count = await page.evaluate("() => document.querySelectorAll('#node-table-body tr').length")
        table_visible = await page.evaluate("() => !document.getElementById('node-table-view').classList.contains('hidden')")
        cards_hidden = await page.evaluate("() => document.getElementById('node-grid-view').classList.contains('hidden')")
        ss_table = str(SCREENSHOT_DIR / "interaction_view_table.png")
        await page.screenshot(path=ss_table)
        results["interactions_tested"]["view_table"] = {
            "table_rows": table_rows_count,
            "table_visible": table_visible,
            "cards_hidden": cards_hidden,
            "screenshot": ss_table
        }

        # View Mode Toggle back to Cards View
        await page.click("[data-testid='btn-view-cards']")
        await page.wait_for_timeout(300)

        # 1-Click Copy Cluster & Tooltip Feedback
        print("Testing 1-Click Copy Cluster & Tooltip Feedback...")
        first_copy_btn = await page.query_selector(".btn-copy-main")
        if first_copy_btn:
            await first_copy_btn.click()
            await page.wait_for_timeout(200)
            btn_has_copied_class = await page.evaluate("""() => {
                const btn = document.querySelector('.btn-copy-main');
                return btn ? btn.classList.contains('copied') : false;
            }""")
            ss_copied = str(SCREENSHOT_DIR / "interaction_copy_feedback.png")
            await page.screenshot(path=ss_copied)
            results["interactions_tested"]["copy_button"] = {
                "has_copied_class": btn_has_copied_class,
                "screenshot": ss_copied
            }

        # Multi-Format Copy Menu Dropdown
        print("Testing Copy Dropdown Menu...")
        first_caret = await page.query_selector(".btn-copy-caret")
        if first_caret:
            await first_caret.click()
            await page.wait_for_timeout(300)
            menu_open = await page.evaluate("() => document.querySelectorAll('.copy-menu.show').length > 0")
            ss_copymenu = str(SCREENSHOT_DIR / "interaction_copy_dropdown.png")
            await page.screenshot(path=ss_copymenu)
            results["interactions_tested"]["copy_menu"] = {
                "is_open": menu_open,
                "screenshot": ss_copymenu
            }
            # Click outside to close
            await page.click("body")
            await page.wait_for_timeout(200)

        # Slide-Over Egress Diagnostic Drawer
        print("Testing Slide-Over Egress Diagnostic Drawer...")
        first_probe_btn = await page.query_selector(".btn-probe")
        if first_probe_btn:
            await first_probe_btn.click()
            await page.wait_for_timeout(500)
            drawer_visible = await page.evaluate("() => !document.getElementById('egress-drawer').classList.contains('hidden')")
            drawer_title = await page.evaluate("() => document.getElementById('drawer-node-subtitle')?.innerText")
            ss_drawer = str(SCREENSHOT_DIR / "interaction_egress_drawer_open.png")
            await page.screenshot(path=ss_drawer)
            
            # Run cURL test inside drawer
            run_curl_btn = await page.query_selector("#btn-run-egress-test")
            if run_curl_btn:
                await run_curl_btn.click()
                await page.wait_for_timeout(1500)
            
            ss_drawer_run = str(SCREENSHOT_DIR / "interaction_egress_drawer_tested.png")
            await page.screenshot(path=ss_drawer_run)
            
            results["interactions_tested"]["egress_drawer"] = {
                "opened": drawer_visible,
                "subtitle": drawer_title,
                "screenshot_open": ss_drawer,
                "screenshot_tested": ss_drawer_run
            }
            
            # Close drawer
            await page.click("[data-testid='btn-close-egress']")
            await page.wait_for_timeout(300)
            drawer_closed = await page.evaluate("() => document.getElementById('egress-drawer').classList.contains('hidden')")
            results["interactions_tested"]["egress_drawer"]["closed_cleanly"] = drawer_closed

        # Safe Start Modal
        print("Testing Safe Start Configuration Modal...")
        await page.click("#btn-trigger-safe-start")
        await page.wait_for_timeout(400)
        modal_visible = await page.evaluate("() => !document.getElementById('safe-start-modal').classList.contains('hidden')")
        ss_safestart = str(SCREENSHOT_DIR / "interaction_safestart_modal.png")
        await page.screenshot(path=ss_safestart)
        results["interactions_tested"]["safe_start_modal"] = {
            "opened": modal_visible,
            "screenshot": ss_safestart
        }
        await page.click("#safe-start-modal .drawer-close-btn")
        await page.wait_for_timeout(300)

        # Public Credentials Modal
        print("Testing Public Credentials Box Modal...")
        export_btn = await page.query_selector("#btn-open-export")
        if export_btn:
            await export_btn.click()
            await page.wait_for_timeout(400)
            pub_modal_visible = await page.evaluate("() => !document.getElementById('export-modal').classList.contains('hidden')")
            ss_pubmodal = str(SCREENSHOT_DIR / "interaction_public_credentials_modal.png")
            await page.screenshot(path=ss_pubmodal)
            results["interactions_tested"]["public_modal"] = {
                "opened": pub_modal_visible,
                "screenshot": ss_pubmodal
            }
            await page.click("#export-modal .drawer-close-btn")
            await page.wait_for_timeout(300)

        # Empty State Test (adversarial filter search)
        print("Testing Empty State...")
        await page.fill("#filter-search-input", "NONEXISTENT_NODE_XYZ_999")
        await page.wait_for_timeout(400)
        empty_visible = await page.evaluate("() => !document.getElementById('empty-state').classList.contains('hidden')")
        ss_empty = str(SCREENSHOT_DIR / "interaction_empty_state.png")
        await page.screenshot(path=ss_empty)
        results["interactions_tested"]["empty_state"] = {
            "visible": empty_visible,
            "screenshot": ss_empty
        }
        await page.click("#btn-clear-search")
        await page.wait_for_timeout(300)

        await browser.close()

    # Save summary
    summary_path = str(SCREENSHOT_DIR / "audit_summary.json")
    with open(summary_path, "w") as f:
        json.dump(results, f, indent=2)
    print(f"\nAudit complete! Results saved to {summary_path}")
    return results

if __name__ == "__main__":
    asyncio.run(run_audit())
