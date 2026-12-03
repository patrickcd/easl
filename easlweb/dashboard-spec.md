# EASL Internal Dashboard — UI & Functional Specification

## 1. Overall Layout & Grid Structure
The dashboard canvas sits inside a clean, white container surrounded by a light-gray app shell (collapsible sidebar navigation on the left, top bar above). Within the dashboard canvas itself, the layout flows vertically across five distinct rows:

1. **Header Banner:** Full-width (`100%`) brand bar.
2. **Global Filter Bar:** Full-width horizontal row containing 8 dropdown filters and a clear/reset button.
3. **KPI Summary Cards:** 5 equal-width cards (`20%` each) arranged horizontally.
4. **Primary Charts Row:** 3 equal-width chart containers (`33.3%` each) arranged horizontally.
5. **Bottom Analytical Row:** Split into a left-hand data matrix/table (`~42%` width) and a right-hand wide chart container (`~58%` width).

---

## 2. Header & Global Filter Controls
* **Header Banner:**
  * Solid sky-blue background (`#22A7F0` / `#29B6F6` approximation) with crisp white typography.
  * Left-aligned minimalist geometric/thin-line **EASL** wordmark logo.
  * Centered title: **"Internal Dashboard"**.
* **Filter Bar (8 Dropdowns + Reset Icon):**
  * Arranged left-to-right in a single row, each with a small bold label above a white, thin-bordered select box:
    1. **Year** (Currently selected: `2026`)
    2. **Quarter** (Default: `All`)
    3. **Month** (Default: `All`)
    4. **Contract** (Default: `All`)
    5. **Project** (Default: `All`)
    6. **Borough** (Default: `All`)
    7. **Clinician** (Default: `All`)
    8. **Targets** (Default: `All`)
  * **Clear Filters Action:** To the immediate right of the *Targets* dropdown is an eraser/clear-filter icon button (`hx-get` / `hx-post` target to reset all selects to defaults).

---

## 3. KPI Summary Cards (Top Metric Row)
Five identical rectangular cards with a thin light-blue border (`1px solid #81D4FA`), white background, centered small bold titles, and large centered numerical values:

| Card Position | Card Title | Example Value | Formatting Notes |
| :--- | :--- | :--- | :--- |
| **1** | **Total Sessions Delivered** | `2,312.75` | Comma separator, 2 decimal places (supports quarter/half-hour session fractions). |
| **2** | **Target Sessions to date** | `2,709` | Whole integer with comma separator. |
| **3** | **Target per Quater** *(sic)* | `1,038.50` | Comma separator, 2 decimal places *(note spelling in original: "Quater")*. |
| **4** | **Total Contracts** | `36` | Integer count of active/filtered contracts. |
| **5** | **Total Projects** | `104` | Integer count of active/filtered projects. |

---

## 4. Charts & Visualizations (Chart.js Specs)
All four charts share a uniform visual style: a white container framed by a thin light-blue border (`#81D4FA`), a centered bold dark-gray title, solid vibrant blue bars (`#118DFF`), subtle horizontal dashed gridlines, no legend, and horizontal scrollbars along the X-axis when categories overflow the container width.

### A. Middle Row — Chart 1 (Left): "Sessions Delivered by Contract"
* **Chart Type:** Vertical Bar Chart (sorted descending by value).
* **Y-Axis:** Numerical session count (`0` to `~750`, ticks at `0`, `500`).
* **X-Axis:** Contract names rotated `90°` vertically, truncated with ellipses (`NSNO`, `H&F`, `Islington...`, `GLA`, `Passage...`, `Merton`, `St Mung...`, `Hounslo...`, `Richmon...`, etc.). Horizontal scrollbar enabled.
* **Data Labels:** Positioned directly above bars (e.g., `688.5`, `232.0`, `146.3`, `130.5`, `100.0`).

### B. Middle Row — Chart 2 (Center): "Sessions by Clinician"
* **Chart Type:** Vertical Bar Chart (sorted descending by value).
* **Y-Axis:** Numerical session count (`0` to `~300`, ticks at `0`, `200`).
* **X-Axis:** Clinician names rotated `90°` vertically (`Cathy Ha...`, `Nathan S...`, `Angus St...`, `Ian Martin`, `Jo Hendle`, `Nicola By...`, `Emma W...`, `Patrick G...`, `Ben Neal`, etc.). Horizontal scrollbar enabled.
* **Data Labels:** Positioned directly above bars (`267.8`, `260.3`, `200.8`, `177.3`, `157.0`, `79.3`, `41.3`, `13.5`).

### C. Middle Row — Chart 3 (Right): "Sessions by Task Type"
* **Chart Type:** Vertical Bar Chart (sorted descending by value).
* **Y-Axis:** Numerical session count (`0` to `~800`, ticks at `0`, `500`).
* **X-Axis:** Task/activity categories rotated `90°` vertically (`Assessm...`, `Write Up...`, `Case Dis...`, `OT Asses...`, `Reflectiv...`, `Other M...`, `Seeing Cl...`, `Other Sp...`, `OT Clinic`, `Post Inci...`, `Internal ...`, `Training...`). Horizontal scrollbar enabled.
* **Data Labels:** Positioned directly above bars (`743.5`, `596.5`, `440.5`, `192.5`, `106.0`, `24.3`, `14.0`, `9.5`, `8.8`, `4.5`, `4.3`).

### D. Bottom Row — Chart 4 (Right): "Sessions Delivered by Project"
* **Chart Type:** Wide Vertical Bar Chart (sorted descending by value).
* **Y-Axis:** Numerical session count (`0` to `~150`, ticks at `0`, `100`).
* **X-Axis:** Project names rotated `90°` vertically (`Passage ...`, `GGS Sta...`, `NSNO E...`, `NSNO ...`, `NSNO S...`, `Merton ...`, `Atlas W...`, `Hounslo...`, `Passage ...`, `NSNO C...`, etc.). Horizontal scrollbar enabled.
* **Data Labels:** Positioned directly above bars (`130.5`, `117.3`, `104.5`, `100.0`, `79.0`, `66.3`, `64.0`, `62.0`, `56.5`, `51.8`, `36.5`, `32.3`, `31.8`, `28.0`, `26.5`, `24.3`).

---

## 5. Data Table / Expandable Matrix (Bottom Left)
A hierarchical, scrollable table framed in the same light-blue border (`#81D4FA`), featuring a vertical scrollbar on the right and a sticky footer row.

* **Columns (Left to Right):**
  1. **Contract** (Left-aligned text with a `[+]` expand/collapse icon next to each row, allowing management to drill down into the underlying **Projects** for that contract).
  2. **Target Sessions per Qtr** (Right-aligned, 2 decimal places; blank if no target is set for that contract).
  3. **Target Sessions to Date** (Right-aligned integer; blank if no target is set).
  4. **Sessions Delivered** (Right-aligned, 2 decimal places).
* **Row Styling:** Subtle alternating light-gray/white zebra striping, separated from the header and total row by thin solid dark-blue/slate horizontal rules.
* **Sample Rows:**
  * `[+] De Paul Youth Hub` | *(blank)* | *(blank)* | *(blank)*
  * `[+] Elizabeth Casson` | *(blank)* | *(blank)* | `2.00`
  * `[+] GLA` | `79.00` | `206` | `139.50`
  * `[+] Glass Door` | `8.00` | `21` | `17.50`
  * `[+] Grange Rd, St Mungos` | `11.00` | `29` | `32.25`
  * `[+] H&F` | `84.00` | `219` | `232.00`
  * `[+] H&F MH Pathway` | *(blank)* | *(blank)* | *(blank)*
  * `[+] Hounslow, St Mungos` | `38.00` | `99` | `99.75`
* **Sticky Footer Row (Bold):**
  * **Total** | **`1,038.50`** | **`2,709`** | **`2,312.75`** *(Note: These totals dynamically mirror the first three KPI cards at the top of the page)*.

---

## 6. Notes on Surrounding Shell & Multi-Page Context
* **Left Sidebar Navigation (App Shell):** In the current Dynamics/Power Apps wrapper, there is a collapsible left sidebar containing links for *Home*, *Recent*, *Pinned*, **Task Records** (*My Task Records*), **Admin** (*Task Records*, *Boroughs*, *Clients*, *Contracts*, *Projects*, *Users*, *External Clinicians*, *Targets*), and **Dashboard** (*Report Display*).
* **Report Pagination:** At the very bottom of the Power BI embed, there is a `< 1 of 3 >` page switcher, indicating this view is Page 1 of a 3-page report suite.
