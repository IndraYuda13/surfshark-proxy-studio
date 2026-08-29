# DESIGN DNA — SURFSHARK PROXY STUDIO (SURFSTUDIO-001)

**Product:** Surfshark Proxy Studio  
**Version:** 1.0.0-PROD  
**Author:** AURORA (Product Design Intelligence & Art Direction Director)  
**Collaborator:** FRAME (Frontend Architecture via A2A Consensus)  
**Target:** Web Control Center (`/root/.openclaw/workspace/projects/surfshark-proxy-studio`)  
**Design Archetype:** Apple-Grade Dark Minimalist Telemetry & Precision Node Canvas  

---

## 1. Product Understanding & Strategic Context

### 1.1 Core Domain & Mission
**Surfshark Proxy Studio** is a private automation proxy pool and node orchestrator. It manages dedicated OpenVPN node containers connected to Surfshark's global VPN infrastructure, exposes local HTTP/SOCKS5 endpoints, runs intelligent anti-detection scoring (IP quality, reCAPTCHA readiness, fraud risk), orchestrates sequential safe-start warmups to prevent authentication bursts, and allows operators to filter, rotate, restart, test egress, and export proxy credentials with zero friction.

### 1.2 Target Audience & Personas
1. **Automation & Web Scraping Engineers:** Power users who need reliable, high-grade residential/data-center exit lanes, requiring fast filtering between **Physical** and **Virtual** servers, instant proxy string copies (`host:port:user:pass`, `curl`, `export HTTP_PROXY`), and zero-latency node rotation.
2. **Security & Anti-Bot Researchers:** Analysts checking IP reputation scores, fraud risk benchmarks, and Google/reCAPTCHA token readiness across regions.
3. **Internal Fleet Operators (Indra / Boskuu):** Users demanding an Apple-grade, calm, responsive, and visually impeccable control room with high data density, zero visual noise, and zero AI slop.

### 1.3 Environment of Use & Cognitive Context
- **Environment:** Multi-monitor desktop workstations, dark development IDEs, or mobile triage screens.
- **Information Density:** High & Balanced (Density Dial: 7.5/10). Dense telemetry stats without claustrophobic terminal clutter.
- **Usage Frequency:** Active daily operations during scraping campaigns, safe-start warmups, and node triage.
- **Emotional Target:** Calm technical authority, surgical Apple-grade minimalism, micro-interactions with immediate visual feedback (<15ms), specular precision, zero unmotivated glow.

### 1.4 Prohibited Aesthetics & Clichés (Strict Anti-AI Slop)
- ❌ **NO Unmotivated Purple/Cyan Background Glow:** No arbitrary fuzzy radial blobs or rainbow glows.
- ❌ **NO Generic 4-Box KPI Grid:** Replaced with an integrated **Apple-Grade Telemetry Command Ribbon** with specular rim highlights.
- ❌ **NO Cluttered Terminal Monospace Walls:** Monospace is strictly reserved for tabular numbers (`font-variant-numeric: tabular-nums`), IP addresses, ports, and code snippets. Main UI uses the Apple native system font stack.
- ❌ **NO Raw Emoji Icons:** 100% monoline precision SVG icons (stroke-width 1.75px, viewBox 0 0 24 24).
- ❌ **NO Over-Rounded Clunky Bubbles:** Controlled squircle curvature (`border-radius: 12px` for cards, `8px` for controls, `9999px` for segmented pill tabs).

---

## 2. Multi-Direction Exploration & Selection Matrix

Three viable, structurally distinct UI architectures were explored for Surfshark Proxy Studio:

| Dimension | Direction A: Apple Minimalist Precision (Selected) | Direction B: Industrial Matrix Split-View | Direction C: Modular Bento Dashboard |
|---|---|---|---|
| **Shell Archetype** | **Translucent Header + Sticky Filter Strip + Dual-Mode Matrix** | 2-Pane Left Tree Rail + Right Data Grid | 3-Column Bento Tile Grid with Floating Panels |
| **Navigation & Filter** | **Top Command Bar + Segmented Pill Switcher (All/Physical/Virtual)** | Left Accordion Location Tree + Top Filter Bar | Top Tabbed Navigation + Dropdown Filter Bar |
| **Data Presentation** | **Hybrid Adaptive Grid (Node Cards & Compact Dense Table Switcher)** | Fixed 38px High-Density Virtualized Table | Asymmetrical Bento Metric Cards with Drawer |
| **Physical vs Virtual** | **Emerald ([PHYSICAL]) vs Cyan/Slate ([VIRTUAL]) Specular Badges** | Text Tag Column [PHY] vs [VIR] | Icon-only glyphs on card corners |
| **Egress Test UX** | **Right Slide-Over Telemetry Drawer with Interactive Terminal** | Bottom Dock Terminal Pane (Split Horizon) | Modal Dialog Popover |
| **Quick Action Ergonomics** | **1-Click Copy Dropdown (`curl`, `socks5`, `http`, `raw`) + Micro Action Bar** | Context Menu Right-Click + Toolbar Action Buttons | Card Hover Overlay Buttons |
| **Density Dial** | **7.5 / 10** (Optimal Balance of Clarity & Power) | 9.5 / 10 (Very Dense, Higher Cognitive Load) | 6.0 / 10 (Spacious, Lower Node Count per Screen) |
| **Anti-AI-Slop Integrity** | **10 / 10** (Precision specular rims, deep carbon slate, clean contrast) | 8.5 / 10 (Somewhat rigid terminal look) | 7.0 / 10 (Risk of generic bento cliché) |
| **Product Fit Score** | **9.9 / 10** | 8.3 / 10 | 7.8 / 10 |

### Winning Direction Justification
**Direction A (Apple Minimalist Precision)** delivers the highest operator efficiency: instant scannability of node health, distinct visual differentiation of physical vs virtual infrastructure, seamless one-click extraction of credentials, non-intrusive safe-start monitoring, and a frictionless slide-over egress live test drawer.

---

## 3. Surface Language & Spatial Hierarchy

```
+----------------------------------------------------------------------------------------------------+
| L0: CANVAS BASE (#0B0F17 - Deep Carbon Slate with 1px Subpixel Grid Pattern)                       |
|                                                                                                    |
|  +----------------------------------------------------------------------------------------------+  |
|  | L1: TRANSLUCENT TOP COMMAND HEADER (h-16): backdrop-filter: blur(20px) | border-b: rgba(255,255,255,0.08)|
|  | [Brand: Surfshark Studio] [Safe-Start Trigger & Status] [Global Telemetry Chips] [Refresh CTA] |  |
|  +----------------------------------------------------------------------------------------------+  |
|                                                                                                    |
|  +----------------------------------------------------------------------------------------------+  |
|  | L2: INTERACTIVE FILTER TOOLBAR (h-14): Sticky Bar with Specular Highlight                    |  |
|  | [Search Input] [Country Multi-Select] [Type Pills: ALL | PHYSICAL | VIRTUAL] [Risk Slider] [Sort]|
|  +----------------------------------------------------------------------------------------------+  |
|                                                                                                    |
|  +----------------------------------------------------------------------------------------------+  |
|  | L1/L2: ADAPTIVE NODE MATRIX (Grid of Precision Node Cards or Dense Table Rows)                 |  |
|  |  +--------------------------------+  +--------------------------------+                          |
|  |  | NODE-01 [ID-JAK]    [PHYSICAL] |  | NODE-02 [SG-SNG]    [VIRTUAL]  |                          |
|  |  | 103.145.24.12:31001   (18ms)     |  | 149.28.15.42:31002    (42ms)     |                          |
|  |  | Score: 98 (A+) | Risk: 0 (Clean)|  | Score: 85 (B) | Risk: 12 (Low) |                          |
|  |  | [Copy: raw/curl/socks5] [Actions] |  | [Copy: raw/curl/socks5] [Actions] |                          |
|  |  +--------------------------------+  +--------------------------------+                          |
|  +----------------------------------------------------------------------------------------------+  |
|                                                                                                    |
|  +----------------------------------------------------------------------------------------------+  |
|  | L3: SLIDE-OVER EGRESS TEST DRAWER (w-120 / 480px): Live Curl Diagnostic Terminal Output       |  |
|  +----------------------------------------------------------------------------------------------+  |
+----------------------------------------------------------------------------------------------------+
```

### 3.1 Surface Elevation Stack
1. **L0 — Canvas Base:** `#0B0F17` (Deep carbon obsidian; subtle subpixel noise, zero jarring neon).
2. **L1 — Structural Panels & Cards:** `rgba(17, 24, 39, 0.72)` with `backdrop-filter: blur(20px) saturate(180%)`, border: `1px solid rgba(255, 255, 255, 0.08)`, and specular top rim highlight `inset 0 1px 0 0 rgba(255, 255, 255, 0.08)`.
3. **L2 — Interactive Elements, Inputs & Selected Pills:** `rgba(28, 38, 58, 0.85)` with active border: `1px solid rgba(56, 189, 248, 0.4)`.
4. **L3 — Overlays, Slide-Over Drawers & Modals:** `rgba(13, 19, 32, 0.96)` with `backdrop-filter: blur(32px)`, border-left: `1px solid rgba(255, 255, 255, 0.12)`, shadow: `0 25px 50px -12px rgba(0, 0, 0, 0.85)`.
5. **L4 — Micro-Tooltips & Copy Feedbacks:** `rgba(15, 23, 42, 0.98)` with emerald highlight `1px solid rgba(52, 211, 153, 0.4)`.

---

## 4. Typography & Numeric Precision

- **Primary UI Font Stack:** `system-ui, -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", Inter, "Segoe UI", Roboto, sans-serif`
- **Monospaced Data & Code Stack:** `ui-monospace, "SF Mono", "JetBrains Mono", Menlo, Monaco, Consolas, monospace`
- **Tabular Numbers Mandatory:** All numeric telemetry, counts, latencies, ports, risk scores, and IP strings MUST carry `font-variant-numeric: tabular-nums` to eliminate layout jitter.

### Typography Scale
- **Header Title:** `20px` / `font-weight: 600` / `letter-spacing: -0.02em`
- **Section & Card Title:** `14px` / `font-weight: 600` / `letter-spacing: -0.01em`
- **Telemetry Big Metric:** `22px` / `font-weight: 700` / `font-variant-numeric: tabular-nums`
- **Body & Label:** `13px` / `font-weight: 400` / `line-height: 1.5`
- **Subtext & Metadata:** `11px` / `font-weight: 500` / `color: var(--text-muted)`
- **Badge / Chip Text:** `10px` / `font-weight: 600` / `text-transform: uppercase` / `letter-spacing: 0.05em`
- **Code / Monospace:** `12px` / `font-family: var(--font-mono)` / `line-height: 1.4`

---

## 5. Color Tokens & Semantic Roles

```css
:root {
  /* Surface Layers */
  --bg-canvas: #0B0F17;
  --surface-panel: rgba(17, 24, 39, 0.72);
  --surface-card: rgba(21, 30, 49, 0.65);
  --surface-card-hover: rgba(30, 42, 68, 0.80);
  --surface-elevated: rgba(28, 38, 58, 0.90);
  --surface-overlay: rgba(13, 19, 32, 0.96);

  /* Borders & Specular Rim */
  --border-subtle: rgba(255, 255, 255, 0.08);
  --border-medium: rgba(255, 255, 255, 0.14);
  --border-specular: inset 0 1px 0 0 rgba(255, 255, 255, 0.09);
  --border-focus: rgba(56, 189, 248, 0.50);

  /* Typography Colors */
  --text-primary: #F8FAFC;
  --text-secondary: #94A3B8;
  --text-muted: #64748B;
  --text-inverse: #0F172A;

  /* Infrastructure Semantics (PHYSICAL vs VIRTUAL) */
  --physical-bg: rgba(16, 185, 129, 0.12);
  --physical-border: rgba(16, 185, 129, 0.32);
  --physical-text: #34D399;
  --physical-solid: #10B981;

  --virtual-bg: rgba(56, 189, 248, 0.12);
  --virtual-border: rgba(56, 189, 248, 0.32);
  --virtual-text: #38BDF8;
  --virtual-solid: #0EA5E9;

  /* Health & Score Semantics */
  --status-healthy: #10B981;
  --status-warning: #F59E0B;
  --status-danger: #EF4444;
  --status-offline: #64748B;

  /* Accents & Brand */
  --accent-cyan: #06B6D4;
  --accent-emerald: #10B981;
  --accent-blue: #3B82F6;
}
```

---

## 6. Signature Visual & Interaction Motifs

1. **Physical vs Virtual Infrastructure Signature Badges:**
   - **[PHYSICAL]**: Glowing emerald micro-pill with a solid green status pulse, indicating dedicated hardware bare-metal exit location.
   - **[VIRTUAL]**: Translucent cyan-slate micro-pill with a concentric ring glyph, indicating software-routed/virtual exit location.
2. **Instant 1-Click Multi-Format Copy Cluster:**
   - Split button: Click main area = copies default `host:port:user:pass` (or `http://127.0.0.1:port`); click caret = opens 1-click formats for `cURL Command`, `SOCKS5 Proxy`, `HTTP Proxy`, and `Python Requests Dict`. Shows immediate tactile checkmark transition with soundless visual confirmation (`.copied` state for 1.5s).
3. **Apple Segmented Pill Switcher:**
   - Smooth sliding indicator behind `ALL`, `PHYSICAL`, and `VIRTUAL` tabs with zero page reload and instant local DOM reflow.
4. **Slide-Over Egress Diagnostic Terminal:**
   - Right-side slide-over sheet executing real-time `curl_test` with colored status badges (`HTTP 200`, `Latency 24ms`, `Outbound IP`, `Country/ASN Match`), payload viewer, and copy output button.
5. **Safe-Start Warmup Horizon Bar:**
   - Dedicated subtle status banner showing node activation queue, cooldown timers, and lock state to prevent Surfshark auth burst failures.

---

## 7. Anti-Pattern Prohibition Rules

- 🚫 **No Jarring Background Gradients:** No harsh purple/magenta neon radial flares.
- 🚫 **No Layout Shifting:** Fixed height headers, tabular numbers, and reserved skeleton dimensions.
- 🚫 **No Emoji Glyphs:** 100% precision inline SVG icons with `stroke-width: 1.75px` and `viewBox: 0 0 24 24`.
- 🚫 **No External CDN Assets:** 100% self-contained styles, SVG definitions, and vanilla scripts directly served by FastAPI.
