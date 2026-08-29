# UI STYLE FINGERPRINT — SURFSHARK PROXY STUDIO

**Project:** Surfshark Proxy Studio (`/root/.openclaw/workspace/projects/surfshark-proxy-studio`)  
**Design Version:** 1.0.0-PROD  
**Author:** AURORA (Product Design Intelligence & Art Direction Director)  
**Governance Standard:** Fleet UI Diversity Governance V3.3  

---

## 1. Portfolio Context & Anti-Cherry-Picking Invariant
Under Fleet UI Diversity Governance V3.3, Surfshark Proxy Studio has been systematically compared against the Negative Reference Portfolio of recent fleet projects to prevent visual homogenization, token gaming, and macro-layout repetition:

| Project Name | Archetype & Layout | Primary Theme & Dominant Palette | Metric / Data Formula | Why Distinct / Collision Analysis |
|---|---|---|---|---|
| **ProxyMatrix** | Cyber-Glass Telemetry Matrix with Collapsible Bottom AI Crawler Dock | Dark Obsidian & Electric Azure (`#0A0D14`, `#38BDF8`) | 5-cell Horizon Glass Ribbon + Virtualized 5,000+ proxy row grid | Distinct Archetype: ProxyMatrix is an open-internet harvester with crawler streams; Surfshark Proxy Studio is a dedicated private OpenVPN node pool orchestrator with Physical vs Virtual infrastructure classification. |
| **Indra Yuda Portfolio** | Clean Editorial Horizon with Floating Segmented Island Nav | Airy Crisp Off-White & Specular Snow (`#FAFAFA`, `#0F172A`) | Contextual case study metric chips in headers | Distinct Domain: Personal engineering portfolio vs High-security proxy pool orchestrator. |
| **Incident Monitor** | Full-width Operational Telemetry HUD | Dark Obsidian & Crimson Red (`#0B0E14`, `#EF4444`) | 4-box Top KPI Grid + Monospace Log Stream | Distinct Structure: Generic 4-box grid avoided; Surfshark Proxy Studio uses a Compact Translucent Command Bar with Integrated Telemetry Chips and Server Type Segmented Pills. |
| **TimesFM Trading Terminal** | Dense Financial Quad-Split Workspace | Dark Navy & High-Contrast Neon (`#0A0F1D`, `#10B981`) | Multi-pane ticker bars & order book ledger | Distinct Domain: Financial charting & quad-split panels vs High-density proxy node matrix with live egress test drawer. |
| **Quant Entropy Telemetry** | Monospace Cybernetic Telemetry | Pure OLED Black & Amber Grid (`#000000`, `#F59E0B`) | Raw ASCII streams & dense tabular matrices | Distinct Visuals: Raw terminal dump vs Apple-grade Dark Minimalist Precision with specular rim highlights. |
| **LemonTopup 3D Frontend** | High-Conversion Gaming E-Commerce | Dark Emerald & Gold Glass (`#05130D`, `#10B981`) | Product SKU grid + 3-step checkout drawer | Distinct Domain: E-commerce topup SKU flow vs Network node infrastructure management. |
| **Uncommon API Mission Control** | Split Horizon Command Canvas | Cool Slate & Electric Azure (`#0F172A`, `#38BDF8`) | Header command bar + split test runner | Distinct Interaction: API schema debugger vs Private proxy pool node lifecycle & egress diagnostic drawer. |

**Diversity Assertion:** ZERO MACRO_COLLISION. Surfshark Proxy Studio introduces the **Apple-Grade Dark Minimalist Telemetry & Precision Node Canvas** archetype: combining a translucent glass command bar, an integrated horizontal telemetry ribbon, an instant multi-dimensional filter bar with Physical/Virtual segmented pills, a high-density dual-view node matrix (dense table vs responsive card grid), an ergonomic slide-over egress diagnostic drawer, and a dedicated safe-start warmup control interface.

---

## 2. 12 Mandatory Macro-Composition Dimensions

### 1. Application Shell Archetype
- **Archetype:** **Apple-Grade Dark Minimalist Telemetry & Precision Node Canvas**.
- **Shell Structure:** Full-viewport dark canvas (`#080C14`) with a fixed translucent top command header (`backdrop-filter: blur(16px)`), integrated telemetry horizon ribbon, sticky filter control bar with smooth segmented pills, dual-view node canvas (60fps dense table matrix vs responsive card grid), and a right slide-over egress diagnostic drawer (`w-[480px]`).

### 2. Navigation Model
- **Model:** **Integrated Top Command Strip with Segmented Physical/Virtual Infrastructure Switcher**.
- **Behavior:** Fixed `top-0 z-40` bar (`h-14`), frosted deep slate glass (`rgba(13, 19, 33, 0.82)`), 1px specular rim highlight (`inset 0 1px 0 0 rgba(255, 255, 255, 0.09)`). Houses brand mark, pool health beacon, safe-start queue monitor, and telemetry summary chips.

### 3. Viewport Zoning & Grid Rhythm
- **Rhythm:** Disciplined 4px/8px modular rhythm optimized for swift node triage and zero visual fatigue.
- **Section Sequence:**
  1. *Top Command Header (h-14):* Brand mark, Pool Health Beacon, Safe-Start State Chip, Telemetry Horizon Chips (Total, Active, Physical, Virtual, Health Score), and Quick Action triggers.
  2. *Granular Filter Control Bar (h-14):* Search Omnibox, Country Multi-Picker, Segmented Server Type Pills (`[All]`, `[Physical]`, `[Virtual]`), Risk Max Slider (`0-100`), Sort Selector, and View Mode Toggle (Table / Grid).
  3. *Main Node Matrix (flex-1):* Dual-view viewport. Dense tabular matrix (48px fixed rows) with instant 1-click proxy copy and real-time status badges, or 3-column responsive card grid.
  4. *Slide-Over Egress Diagnostic Drawer (w-[480px]):* Slide-over panel on desktop / full bottom sheet on mobile (<768px) with live cURL executor, latency benchmark, IP quality inspector, and safe-start batch configuration.
  5. *Status Footer:* Discreet status bar indicating local gateway binding (`127.0.0.1:8600`), egress IP count, and catalog sync timestamp.

### 4. Primary Information Hierarchy
1. **Tier 1 (Global Pool State):** Pool online status, total vs active node count, physical vs virtual distribution, and average IP health score.
2. **Tier 2 (Actionable Query & Filter):** Search query, country selection, server type tab (`ALL` / `PHYSICAL` / `VIRTUAL`), and risk threshold ceiling.
3. **Tier 3 (Node Telemetry & Classification):** Node ID, Server Type Badge (`[PHYSICAL]` emerald vs `[VIRTUAL]` cyan), IP address, Country/City, Latency ms badge, Overall Health Score & Grade.
4. **Tier 4 (Operational Node Controls):** 1-click Copy Proxy String (`host:port:user:pass`), 1-click Copy cURL Test, Rotate Node, Restart + Rescan Node, Open Diagnostic Drawer.
5. **Tier 5 (Egress & Safe-Start Diagnostics):** Live cURL egress test response, Safe-start warmup queue, and detailed fraud risk breakdown.

### 5. Metric Presentation Archetype
- **Anti-Formula Rule:** Strictly forbids generic 4-box disconnected KPI cards.
- **Selected Archetype:** **Integrated Telemetry Horizon Ribbon**. An unbroken translucent glass strip in the header with hairline dividers (`border-r border-white/[0.08]`), featuring embedded numeric values with `font-variant-numeric: tabular-nums` and color-coded status micro-indicators.

### 6. Table / List / Card / Matrix Usage
- **Primary View (Dense Table Matrix):** High-density 48px fixed-row table with single-line ellipsis truncation, sticky header, hover row specular highlight (`rgba(255, 255, 255, 0.03)`), and instant action buttons.
- **Secondary View (Responsive Card Grid):** 3-column responsive grid (`minmax(320px, 1fr)`) with card elevation (`rgba(17, 24, 39, 0.70)`), 1px specular rim border, and structured key-value metrics.

### 7. Detail / Drilldown Interaction Model
- **Desktop (>=1024px):** Slide-Over Right Drawer (`w-[480px]`) with smooth backdrop blur (`rgba(0, 0, 0, 0.60)`), focus trapping, `Escape` key listener, and live terminal output streaming.
- **Mobile (<768px):** Gesture-dismissible bottom sheet (`max-h-[85vh]`, `rounded-t-2xl`).

### 8. Surface Language & Elevation
- **Base Canvas:** `#080C14` (Deep obsidian navy).
- **Surface Elevation 1 (Containers/Command Bar):** `rgba(13, 19, 33, 0.82)` with `backdrop-filter: blur(16px)` and 1px border `rgba(255, 255, 255, 0.08)`.
- **Surface Elevation 2 (Active Cards & Rows):** `rgba(21, 29, 48, 0.75)` with specular rim highlight `inset 0 1px 0 0 rgba(255, 255, 255, 0.12)`.
- **Overlay Surface (Drawers & Modals):** `rgba(10, 15, 26, 0.95)` with deep diffusion drop-shadow (`0 20px 40px -10px rgba(0, 0, 0, 0.80)`).

### 9. Typography Role System & Proportions
- **Display & UI Controls:** Apple Native System Font Stack (`-apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Inter, sans-serif`, weights 400, 500, 600, 700) with optical tracking (`-0.015em`).
- **Data, IP Addresses, Ports, Latencies & Code:** `ui-monospace, "SF Mono", "JetBrains Mono", Menlo, Consolas, monospace` with `font-variant-numeric: tabular-nums` for rock-solid column alignment.

### 10. Density Dial (1-10)
- **Density Setting:** **7.5 / 10 (Apple-Grade Balanced Precision)**.
- Fixed 48px rows in table mode, compact 12px/16px padding, tightly controlled font sizes (13px for body data, 11px for status micro-badges), displaying 14+ node rows above the fold on standard desktop viewports.

### 11. Motion & Live-State Presentation
- **Motion Dial:** **4 / 10 (Subtle, High-Precision Apple Physics)**.
- Live pulse: 2s subtle breathing opacity pulse on emerald pool online beacon (`#10B981`).
- Copy feedback: 180ms micro-spring checkmark swap with emerald badge flash ("Copied!").
- Drawer slide: 280ms `cubic-bezier(0.16, 1, 0.3, 1)` ease-out transform.

### 12. Signature Visual Motifs
1. **[PHYSICAL] vs [VIRTUAL] Infrastructure Badges:**
   - Physical: Emerald palette (`bg-emerald-500/10 text-emerald-400 border-emerald-500/30`) with solid square icon.
   - Virtual: Cyan palette (`bg-cyan-500/10 text-cyan-400 border-cyan-500/30`) with concentric double-circle icon.
2. **Apple Segmented Pill Switcher:** Sliding pill background container for instant filtering (`[All]`, `[Physical]`, `[Virtual]`).
3. **1-Click Multi-Format Copy Dropdown:** Instant copy for `host:port:user:pass`, `curl -x`, and `export HTTP_PROXY`.
4. **Slide-Over Egress Diagnostic Terminal:** Real-time egress cURL tester with live latency and HTTP status inspection.
5. **Safe-Start Warmup Horizon Bar:** Queue visualization for sequential OpenVPN container warmups.
