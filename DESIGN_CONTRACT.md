# DESIGN CONTRACT — SURFSHARK PROXY STUDIO (SURFSTUDIO-001 / SURFSTUDIO-003)

**Product:** Surfshark Proxy Studio  
**Version:** 1.0.0-PROD  
**Author:** AURORA (Product Design Intelligence & Art Direction Director)  
**Collaborator:** FRAME (Frontend Architecture via A2A Consensus)  
**Target:** Frontend Implementation (`src/proxy_studio/api.py` or dedicated template/static assets)  
**Consumer:** FRAME (`SURFSTUDIO-003`)  
**QA Authority:** LENS (`SURFSTUDIO-004`)  

---

## 1. DOM Architecture & Layout Blueprint

```html
<div class="app-layout" id="app-root">
  <!-- 1. TOP COMMAND HEADER -->
  <header class="app-header" data-testid="telemetry-header">
    <div class="header-inner">
      <div class="brand-cluster">
        <svg class="brand-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor">...</svg>
        <div class="brand-meta">
          <span class="brand-title">SURFSHARK PROXY STUDIO</span>
          <span class="brand-status-pill" id="pool-state-badge">
            <span class="status-dot"></span>
            <span id="pool-state-text">POOL ONLINE</span>
          </span>
        </div>
      </div>

      <!-- Safe Start Status Mini-Widget -->
      <div class="safe-start-chip" id="safe-start-indicator" data-testid="safe-start-status">
        <span class="safe-label">SAFE-START:</span>
        <span class="safe-val" id="safe-start-state">IDLE</span>
        <button class="btn-xs btn-outline" id="btn-trigger-safe-start" onclick="openSafeStartModal()">Configure</button>
      </div>

      <!-- Telemetry Horizon Chips -->
      <div class="telemetry-ribbon">
        <div class="telemetry-chip" data-testid="telemetry-total-nodes">
          <span class="chip-label">TOTAL NODES</span>
          <span class="chip-val tabular-nums" id="stat-total-nodes">0</span>
        </div>
        <div class="telemetry-chip" data-testid="telemetry-active-nodes">
          <span class="chip-label">ACTIVE</span>
          <span class="chip-val text-emerald tabular-nums" id="stat-active-nodes">0</span>
        </div>
        <div class="telemetry-chip" data-testid="telemetry-physical-nodes">
          <span class="chip-label">PHYSICAL</span>
          <span class="chip-val text-emerald tabular-nums" id="stat-physical-nodes">0</span>
        </div>
        <div class="telemetry-chip" data-testid="telemetry-virtual-nodes">
          <span class="chip-label">VIRTUAL</span>
          <span class="chip-val text-cyan tabular-nums" id="stat-virtual-nodes">0</span>
        </div>
        <div class="telemetry-chip" data-testid="telemetry-avg-latency">
          <span class="chip-label">AVG LATENCY</span>
          <span class="chip-val tabular-nums" id="stat-avg-latency">-- ms</span>
        </div>
        <div class="telemetry-chip" data-testid="telemetry-health-score">
          <span class="chip-label">HEALTH SCORE</span>
          <span class="chip-val text-emerald tabular-nums" id="stat-health-score">100%</span>
        </div>
      </div>

      <div class="header-actions">
        <button class="btn-refresh" id="btn-global-refresh" onclick="refreshDashboard()" data-testid="btn-global-refresh" title="Refresh Dashboard">
          <svg class="icon-sm" viewBox="0 0 24 24" fill="none" stroke="currentColor">...</svg>
          <span>Refresh</span>
        </button>
      </div>
    </div>
  </header>

  <!-- 2. STICKY FILTER & CONTROL TOOLBAR -->
  <section class="toolbar-section" data-testid="filter-toolbar">
    <div class="toolbar-inner">
      <!-- Search Input -->
      <div class="search-box">
        <svg class="search-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor">...</svg>
        <input 
          type="text" 
          id="filter-search-input" 
          class="input-search" 
          placeholder="Search by Node ID, IP, Country, City, ISP..." 
          data-testid="filter-search"
          oninput="applyFilters()"
        />
        <button class="search-clear-btn" id="btn-clear-search" onclick="clearSearch()">✕</button>
      </div>

      <!-- Country Multi-Select / Dropdown -->
      <div class="filter-group">
        <label for="filter-country-select" class="sr-only">Country</label>
        <select id="filter-country-select" class="select-control" data-testid="filter-country-select" onchange="applyFilters()">
          <option value="ALL">All Countries (Global)</option>
          <!-- Dynamic country options -->
        </select>
      </div>

      <!-- Segmented Server Type Pill: ALL / PHYSICAL / VIRTUAL -->
      <div class="segmented-control" data-testid="filter-type-segmented" role="tablist">
        <button class="segment-btn active" data-type="ALL" onclick="setServerTypeFilter('ALL')" role="tab" aria-selected="true" data-testid="tab-type-all">ALL</button>
        <button class="segment-btn" data-type="PHYSICAL" onclick="setServerTypeFilter('PHYSICAL')" role="tab" aria-selected="false" data-testid="tab-type-physical">
          <span class="dot-physical"></span> PHYSICAL
        </button>
        <button class="segment-btn" data-type="VIRTUAL" onclick="setServerTypeFilter('VIRTUAL')" role="tab" aria-selected="false" data-testid="tab-type-virtual">
          <span class="dot-virtual"></span> VIRTUAL
        </button>
      </div>

      <!-- Max Risk Slider -->
      <div class="slider-group">
        <span class="slider-label">Max Risk: <strong id="risk-slider-val" class="tabular-nums">100</strong></span>
        <input 
          type="range" 
          id="filter-risk-slider" 
          class="slider-control" 
          min="0" 
          max="100" 
          value="100" 
          data-testid="filter-risk-slider"
          oninput="updateRiskValue(this.value); applyFilters();"
        />
      </div>

      <!-- Sort Selector -->
      <div class="filter-group">
        <select id="filter-sort-select" class="select-control" data-testid="filter-sort-select" onchange="applyFilters()">
          <option value="score_desc">Sort: Highest Score</option>
          <option value="latency_asc">Sort: Lowest Latency</option>
          <option value="risk_asc">Sort: Lowest Risk</option>
          <option value="node_asc">Sort: Node ID (A-Z)</option>
        </select>
      </div>

      <!-- View Switcher (Cards / Table) -->
      <div class="view-switcher" role="group" aria-label="Layout View">
        <button class="view-btn active" id="view-cards-btn" onclick="setViewMode('cards')" title="Card View" data-testid="btn-view-cards">
          <svg viewBox="0 0 24 24" class="icon-xs" fill="none" stroke="currentColor">...</svg>
        </button>
        <button class="view-btn" id="view-table-btn" onclick="setViewMode('table')" title="Dense Table View" data-testid="btn-view-table">
          <svg viewBox="0 0 24 24" class="icon-xs" fill="none" stroke="currentColor">...</svg>
        </button>
      </div>
    </div>
  </section>

  <!-- 3. NODE MATRIX CONTAINER -->
  <main class="matrix-main" id="matrix-container">
    <!-- Grid View (Default) -->
    <div class="node-grid" id="node-grid-view" data-testid="node-grid-view">
      <!-- Dynamic Node Cards rendered here -->
    </div>

    <!-- Dense Table View (Alternative) -->
    <div class="node-table-wrapper hidden" id="node-table-view" data-testid="node-table-view">
      <table class="node-table">
        <thead>
          <tr>
            <th>Status</th>
            <th>Node ID</th>
            <th>Type</th>
            <th>Location</th>
            <th>IP Address : Port</th>
            <th>Score & Risk</th>
            <th>Latency</th>
            <th>Quick Actions</th>
          </tr>
        </thead>
        <tbody id="node-table-body">
          <!-- Dynamic Table Rows rendered here -->
        </tbody>
      </table>
    </div>

    <!-- Empty State -->
    <div class="empty-state hidden" id="empty-state" data-testid="empty-state">
      <svg class="empty-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor">...</svg>
      <h3>No matching proxy nodes found</h3>
      <p>Try adjusting your search keywords, server type, or risk threshold slider.</p>
      <button class="btn-sm btn-primary" onclick="resetFilters()">Reset All Filters</button>
    </div>
  </main>

  <!-- 4. SLIDE-OVER EGRESS TEST DRAWER -->
  <aside class="egress-drawer hidden" id="egress-drawer" role="dialog" aria-modal="true" aria-labelledby="drawer-title" data-testid="drawer-egress">
    <div class="drawer-backdrop" onclick="closeEgressDrawer()"></div>
    <div class="drawer-panel">
      <div class="drawer-header">
        <div class="drawer-title-cluster">
          <h2 id="drawer-title" class="drawer-title">Egress Diagnostics & Curl Test</h2>
          <span class="drawer-subtitle" id="drawer-node-subtitle">Node: node-01 (ID-JAK)</span>
        </div>
        <button class="drawer-close-btn" onclick="closeEgressDrawer()" aria-label="Close Drawer" data-testid="btn-close-egress">✕</button>
      </div>

      <div class="drawer-body">
        <!-- Target Selector & Mode -->
        <div class="drawer-form-row">
          <label class="drawer-label">Test Target Endpoint:</label>
          <div class="input-group">
            <input type="text" id="egress-test-url" class="drawer-input" value="https://api.ipify.org?format=json" placeholder="https://..." />
            <button class="btn-primary btn-sm" id="btn-run-egress-test" onclick="executeEgressTest()" data-testid="btn-run-egress-test">
              <span>Execute Probe</span>
            </button>
          </div>
        </div>

        <!-- Generated cURL Command -->
        <div class="code-box-wrapper">
          <div class="code-box-header">
            <span>Generated cURL Command</span>
            <button class="btn-copy-code" onclick="copySnippet('egress-curl-code')" data-testid="btn-copy-egress-curl">Copy</button>
          </div>
          <pre class="code-snippet"><code id="egress-curl-code" class="tabular-nums">curl -s -x http://127.0.0.1:31001 https://api.ipify.org?format=json</code></pre>
        </div>

        <!-- Live Terminal Diagnostic Pane -->
        <div class="terminal-pane" data-testid="egress-result-pane">
          <div class="terminal-header">
            <div class="terminal-dots">
              <span class="t-dot red"></span>
              <span class="t-dot yellow"></span>
              <span class="t-dot green"></span>
            </div>
            <span class="terminal-title">LIVE TELEMETRY OUTPUT</span>
            <span class="terminal-badge" id="egress-status-badge">READY</span>
          </div>
          <div class="terminal-content">
            <div class="terminal-metrics-row">
              <div class="t-metric"><span class="t-label">HTTP Status:</span> <strong id="egress-http-code" class="tabular-nums">--</strong></div>
              <div class="t-metric"><span class="t-label">Latency:</span> <strong id="egress-latency-val" class="tabular-nums">-- ms</strong></div>
              <div class="t-metric"><span class="t-label">Detected Outbound IP:</span> <strong id="egress-outbound-ip" class="tabular-nums">--</strong></div>
            </div>
            <pre class="terminal-output" id="egress-raw-output">// Execute probe to inspect live upstream egress payload...</pre>
          </div>
        </div>
      </div>
    </div>
  </aside>
</div>
```

---

## 2. Card Specification & Node Matrix Contract

### 2.1 Node Card Anatomy (`.node-card`)
Each card represents a single Surfshark container lane:

```html
<article 
  class="node-card" 
  data-node-id="node-01" 
  data-node-type="physical" 
  data-country="ID" 
  data-health="healthy" 
  data-latency="18"
  data-score="98"
  data-testid="node-card-node-01"
>
  <!-- Card Header -->
  <div class="card-header">
    <div class="node-id-cluster">
      <span class="node-status-indicator status-healthy" title="Node Online & Healthy"></span>
      <h3 class="node-title">node-01</h3>
      <span class="country-badge">ID-JAK</span>
    </div>
    <!-- Server Type Badge -->
    <span class="badge-server-type badge-physical" data-testid="node-badge-type-node-01">
      <svg class="badge-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor">...</svg>
      PHYSICAL
    </span>
  </div>

  <!-- Primary Address & Port Row -->
  <div class="card-address-row">
    <div class="address-meta">
      <span class="address-label">ENDPOINT</span>
      <code class="address-text tabular-nums" id="endpoint-node-01">127.0.0.1:31001</code>
    </div>
    <div class="latency-badge" data-testid="node-badge-ping-node-01">
      <span class="latency-dot"></span>
      <span class="latency-val tabular-nums">18 ms</span>
    </div>
  </div>

  <!-- Outbound Info & ISP -->
  <div class="card-details-grid">
    <div class="detail-cell">
      <span class="cell-label">EXIT IP</span>
      <span class="cell-val tabular-nums font-mono">103.145.24.12</span>
    </div>
    <div class="detail-cell">
      <span class="cell-label">ISP / ASN</span>
      <span class="cell-val" title="PT Telkom Indonesia">PT Telkom (AS7713)</span>
    </div>
    <div class="detail-cell">
      <span class="cell-label">OVERALL SCORE</span>
      <span class="cell-val text-emerald font-bold tabular-nums">98 / 100 (A+)</span>
    </div>
    <div class="detail-cell">
      <span class="cell-label">FRAUD RISK</span>
      <span class="cell-val text-emerald tabular-nums">0 (Clean)</span>
    </div>
  </div>

  <!-- Quick Action & Multi-Format Copy Footer -->
  <div class="card-footer">
    <!-- 1-Click Multi-Format Copy Dropdown -->
    <div class="copy-cluster">
      <button 
        class="btn-copy-main" 
        onclick="copyNodeDefault('node-01')" 
        data-testid="btn-quick-copy-node-01" 
        title="Copy default proxy URL"
      >
        <svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor">...</svg>
        <span class="copy-label">Copy Proxy</span>
      </button>
      <button 
        class="btn-copy-menu" 
        onclick="toggleCopyMenu('node-01', event)" 
        aria-haspopup="true" 
        aria-expanded="false" 
        title="More formats"
      >
        <svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor">...</svg>
      </button>
      <!-- Dropdown Menu -->
      <div class="copy-dropdown-menu hidden" id="copy-menu-node-01">
        <button onclick="copyFormat('node-01', 'raw')" data-testid="btn-copy-format-raw-node-01">Host:Port:User:Pass</button>
        <button onclick="copyFormat('node-01', 'http')" data-testid="btn-copy-format-http-node-01">HTTP Proxy URL</button>
        <button onclick="copyFormat('node-01', 'socks5')" data-testid="btn-copy-format-socks5-node-01">SOCKS5 Proxy URL</button>
        <button onclick="copyFormat('node-01', 'curl')" data-testid="btn-copy-format-curl-node-01">cURL Command</button>
        <button onclick="copyFormat('node-01', 'export')" data-testid="btn-copy-format-export-node-01">export HTTP_PROXY</button>
      </div>
    </div>

    <!-- Node Operations Buttons -->
    <div class="node-actions-group">
      <button class="btn-icon-action" onclick="pingNode('node-01')" data-testid="btn-node-ping-node-01" title="Ping & Test Node">
        <svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor">...</svg>
      </button>
      <button class="btn-icon-action" onclick="rotateNode('node-01')" data-testid="btn-node-rotate-node-01" title="Rotate Outbound IP / Profile">
        <svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor">...</svg>
      </button>
      <button class="btn-icon-action" onclick="openEgressForNode('node-01')" data-testid="btn-node-egress-node-01" title="Open Egress Diagnostic Drawer">
        <svg class="icon-xs" viewBox="0 0 24 24" fill="none" stroke="currentColor">...</svg>
      </button>
    </div>
  </div>
</article>
```

---

## 3. CSS Token Specifications & Component Styles

```css
/* ==========================================================================
   SURFSHARK PROXY STUDIO — PRODUCTION CSS TOKEN BINDINGS
   ========================================================================== */

:root {
  /* Surface Layers */
  --bg-canvas: #0B0F17;
  --surface-panel: rgba(17, 24, 39, 0.75);
  --surface-card: rgba(21, 30, 49, 0.65);
  --surface-card-hover: rgba(30, 42, 68, 0.85);
  --surface-elevated: rgba(28, 38, 58, 0.92);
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

  /* Status Indicators */
  --status-healthy: #10B981;
  --status-warning: #F59E0B;
  --status-danger: #EF4444;
  --status-offline: #64748B;

  /* Font Families */
  --font-sans: system-ui, -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", Inter, sans-serif;
  --font-mono: ui-monospace, "SF Mono", "JetBrains Mono", Menlo, Monaco, Consolas, monospace;

  /* Spacing Scale */
  --space-1: 4px;
  --space-2: 8px;
  --space-3: 12px;
  --space-4: 16px;
  --space-6: 24px;
  --space-8: 32px;

  /* Border Radii */
  --radius-sm: 6px;
  --radius-md: 8px;
  --radius-lg: 12px;
  --radius-xl: 16px;
  --radius-pill: 9999px;
}

/* Base Reset & Layout */
* { box-sizing: border-box; margin: 0; padding: 0; }
body {
  background-color: var(--bg-canvas);
  color: var(--text-primary);
  font-family: var(--font-sans);
  min-height: 100vh;
  -webkit-font-smoothing: antialiased;
  overflow-x: hidden;
}

.tabular-nums { font-variant-numeric: tabular-nums; }
.font-mono { font-family: var(--font-mono); }

/* Header & Telemetry */
.app-header {
  position: sticky;
  top: 0;
  z-index: 40;
  backdrop-filter: blur(20px);
  -webkit-backdrop-filter: blur(20px);
  background: var(--surface-panel);
  border-bottom: 1px solid var(--border-subtle);
  padding: var(--space-3) var(--space-6);
}
.header-inner {
  max-width: 1440px;
  margin: 0 auto;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-4);
}
.telemetry-ribbon {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  background: rgba(11, 15, 23, 0.6);
  padding: 4px 8px;
  border-radius: var(--radius-lg);
  border: 1px solid var(--border-subtle);
}
.telemetry-chip {
  display: flex;
  flex-direction: column;
  padding: 4px 10px;
  border-radius: var(--radius-sm);
  background: rgba(255, 255, 255, 0.02);
}
.chip-label { font-size: 9px; font-weight: 600; color: var(--text-muted); letter-spacing: 0.05em; }
.chip-val { font-size: 15px; font-weight: 700; color: var(--text-primary); }

/* Segmented Control */
.segmented-control {
  display: inline-flex;
  background: rgba(15, 23, 42, 0.8);
  padding: 3px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-subtle);
}
.segment-btn {
  background: transparent;
  border: none;
  color: var(--text-secondary);
  font-size: 11px;
  font-weight: 600;
  padding: 6px 14px;
  border-radius: var(--radius-pill);
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 6px;
  transition: all 0.15s ease;
}
.segment-btn.active {
  background: var(--surface-elevated);
  color: var(--text-primary);
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.4), var(--border-specular);
  border: 1px solid var(--border-medium);
}

/* Badges (PHYSICAL vs VIRTUAL) */
.badge-server-type {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.04em;
  padding: 3px 8px;
  border-radius: var(--radius-pill);
}
.badge-physical {
  background: var(--physical-bg);
  color: var(--physical-text);
  border: 1px solid var(--physical-border);
}
.badge-virtual {
  background: var(--virtual-bg);
  color: var(--virtual-text);
  border: 1px solid var(--virtual-border);
}

/* Node Card */
.node-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(320px, 1fr));
  gap: var(--space-4);
  max-width: 1440px;
  margin: var(--space-6) auto;
  padding: 0 var(--space-6);
}
.node-card {
  background: var(--surface-card);
  border: 1px solid var(--border-subtle);
  box-shadow: var(--border-specular), 0 4px 20px rgba(0, 0, 0, 0.3);
  border-radius: var(--radius-lg);
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  transition: transform 0.18s ease, border-color 0.18s ease, box-shadow 0.18s ease;
}
.node-card:hover {
  transform: translateY(-2px);
  border-color: var(--border-medium);
  background: var(--surface-card-hover);
  box-shadow: var(--border-specular), 0 8px 30px rgba(0, 0, 0, 0.45);
}

/* Action Controls */
.btn-copy-main {
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid var(--border-subtle);
  color: var(--text-primary);
  font-size: 12px;
  font-weight: 500;
  padding: 6px 12px;
  border-radius: var(--radius-md) 0 0 var(--radius-md);
  cursor: pointer;
  display: flex;
  align-items: center;
  gap: 6px;
  transition: all 0.15s ease;
}
.btn-copy-menu {
  background: rgba(255, 255, 255, 0.05);
  border: 1px solid var(--border-subtle);
  border-left: none;
  color: var(--text-secondary);
  padding: 6px 8px;
  border-radius: 0 var(--radius-md) var(--radius-md) 0;
  cursor: pointer;
}
.btn-copy-main:hover, .btn-copy-menu:hover {
  background: rgba(255, 255, 255, 0.1);
  color: var(--text-primary);
}

/* Copied feedback state */
.btn-copy-main.copied {
  background: rgba(16, 185, 129, 0.2) !important;
  color: #34D399 !important;
  border-color: rgba(16, 185, 129, 0.4) !important;
}

/* Slide-Over Drawer */
.egress-drawer {
  position: fixed;
  inset: 0;
  z-index: 50;
  display: flex;
  justify-content: flex-end;
}
.drawer-backdrop {
  position: absolute;
  inset: 0;
  background: rgba(0, 0, 0, 0.6);
  backdrop-filter: blur(8px);
}
.drawer-panel {
  position: relative;
  width: min(520px, 100vw);
  height: 100%;
  background: var(--surface-overlay);
  border-left: 1px solid var(--border-medium);
  box-shadow: -10px 0 40px rgba(0, 0, 0, 0.8);
  display: flex;
  flex-direction: column;
  padding: var(--space-6);
  overflow-y: auto;
}
```

---

## 4. Test ID Verification & Acceptance Matrix

FRAME and LENS must verify the following test IDs during build and automated inspection:

| Test ID | Selector / Element | Required Behavioral State |
|---|---|---|
| `telemetry-header` | `<header class="app-header">` | Sticky, contains brand, safe-start badge, telemetry ribbon. |
| `telemetry-total-nodes` | `#stat-total-nodes` | Displays exact total configured nodes. |
| `telemetry-active-nodes` | `#stat-active-nodes` | Displays count of nodes currently passing health check. |
| `telemetry-physical-nodes` | `#stat-physical-nodes` | Displays count of physical server nodes. |
| `telemetry-virtual-nodes` | `#stat-virtual-nodes` | Displays count of virtual server nodes. |
| `telemetry-avg-latency` | `#stat-avg-latency` | Displays rolling mean ping in ms with `tabular-nums`. |
| `filter-search` | `#filter-search-input` | Filters cards/table in-place upon input without reload. |
| `filter-country-select` | `#filter-country-select` | Narrows nodes by country code/name. |
| `filter-type-segmented` | `.segmented-control` | Switches between `ALL`, `PHYSICAL`, and `VIRTUAL`. |
| `filter-risk-slider` | `#filter-risk-slider` | Filters out nodes exceeding selected risk score. |
| `node-card-{id}` | `.node-card[data-node-id="..."]` | Contains node status, endpoint, score, and actions. |
| `node-badge-type-{id}` | `.badge-server-type` | Correctly displays `[PHYSICAL]` (emerald) vs `[VIRTUAL]` (cyan). |
| `btn-quick-copy-{id}` | `.btn-copy-main` | Copies default proxy format, triggers visual `.copied` feedback. |
| `btn-node-ping-{id}` | `.btn-icon-action` (ping) | Triggers single-node re-scan, pulses while loading. |
| `btn-node-rotate-{id}` | `.btn-icon-action` (rotate) | Triggers `POST /nodes/{id}/rotate`, updates IP & score. |
| `drawer-egress` | `#egress-drawer` | Slide-over drawer with curl diagnostic pane. |
| `btn-run-egress-test` | `#btn-run-egress-test` | Executes test egress request and renders live HTTP status/latency. |
