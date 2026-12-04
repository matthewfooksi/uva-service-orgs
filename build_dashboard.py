import html
import json
from collections import Counter
from typing import Any


def load_json(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def count_classified_records(path: str, fallback_count: int) -> int:
    try:
        data = load_json(path)
    except FileNotFoundError:
        return fallback_count
    if isinstance(data, dict):
        records = data.get("records")
        return len(records) if isinstance(records, list) else fallback_count
    if isinstance(data, list):
        return len(data)
    return fallback_count


def main() -> None:
    verified_raw = load_json("verified_service_orgs.json")
    verified: list[dict[str, Any]] = (
        verified_raw if isinstance(verified_raw, list) else (verified_raw.get("records") or [])
    )
    total_verified = len(verified)
    total_raw = count_classified_records("classified_orgs.json", total_verified)

    focus_counts = Counter(
        org.get("service_focus") or "Other / General Service" for org in verified
    )
    sorted_focus = focus_counts.most_common()
    focus_labels = [item[0] for item in sorted_focus]
    focus_values = [item[1] for item in sorted_focus]

    years = [
        org["founding_year"]
        for org in verified
        if isinstance(org.get("founding_year"), int) and 1819 <= org["founding_year"] <= 2026
    ]
    decades = Counter(f"{(y // 10) * 10}s" for y in years)
    sorted_decades = sorted(decades.items())
    decade_labels = [d[0] for d in sorted_decades]
    decade_values = [d[1] for d in sorted_decades]
    decade_filter_options = [d[0] for d in sorted_decades]

    with_email = sum(1 for o in verified if o.get("contact_email"))
    with_website = sum(1 for o in verified if o.get("external_url"))
    with_year = sum(1 for o in verified if isinstance(o.get("founding_year"), int))

    focus_table_rows = []
    for focus_name, cnt in sorted_focus:
        subset = [
            o for o in verified
            if (o.get("service_focus") or "Other / General Service") == focus_name
        ]
        email_cnt = sum(1 for o in subset if o.get("contact_email"))
        web_cnt = sum(1 for o in subset if o.get("external_url"))
        sub_years = [
            o["founding_year"]
            for o in subset
            if isinstance(o.get("founding_year"), int) and 1819 <= o["founding_year"] <= 2026
        ]
        median_yr = str(sorted(sub_years)[len(sub_years) // 2]) if sub_years else "—"
        share_pct = f"{(cnt / total_verified * 100):.1f}%" if total_verified else "0.0%"
        focus_table_rows.append(
            {
                "focus": focus_name,
                "count": cnt,
                "share": share_pct,
                "emails": email_cnt,
                "websites": web_cnt,
                "median_year": median_yr,
            }
        )

    focus_pills_html = "".join(
        f'<button type="button" class="pill-btn" data-focus="{html.escape(lbl)}">'
        f'{html.escape(lbl)} <span class="pill-count">{cnt}</span></button>'
        for lbl, cnt in sorted_focus
    )

    safe_json_payload = json.dumps(verified, ensure_ascii=False).replace("</", "<\\/")

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>UVA Service Organizations Hub</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js"></script>
  <style>
    :root {{
      --uva-navy: #232D4B;
      --uva-navy-dark: #182036;
      --uva-orange: #E57200;
      --uva-orange-soft: #FFF7ED;
      --bg: #F8FAFC;
      --card: #FFFFFF;
      --text: #1E293B;
      --muted: #64748B;
      --border: #E2E8F0;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }}
    header {{
      background: linear-gradient(135deg, var(--uva-navy) 0%, var(--uva-navy-dark) 100%);
      color: white;
      padding: 1.75rem 1.5rem 0 1.5rem;
      border-bottom: 4px solid var(--uva-orange);
    }}
    .container {{
      max-width: 1220px;
      margin: 0 auto;
      padding: 0 1rem;
    }}
    header h1 {{ margin: 0 0 0.35rem 0; font-size: 1.8rem; }}
    header p {{ margin: 0 0 1.25rem 0; color: #CBD5E1; font-size: 0.98rem; }}

    .nav-tabs {{
      display: flex;
      gap: 0.5rem;
    }}
    .tab-btn {{
      background: rgba(255, 255, 255, 0.08);
      color: #E2E8F0;
      border: 1px solid rgba(255, 255, 255, 0.14);
      border-bottom: none;
      padding: 0.7rem 1.25rem;
      font-size: 0.95rem;
      font-weight: 600;
      border-radius: 10px 10px 0 0;
      cursor: pointer;
      transition: background 0.15s ease, color 0.15s ease;
    }}
    .tab-btn:hover {{
      background: rgba(255, 255, 255, 0.16);
      color: white;
    }}
    .tab-btn.active {{
      background: var(--bg);
      color: var(--uva-navy);
    }}

    .page {{
      display: none;
      padding: 1.5rem 0 3rem 0;
    }}
    .page.active {{
      display: block;
    }}

    .stats-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
      gap: 1rem;
      margin-bottom: 1.5rem;
    }}
    .stat-card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 1.1rem 1.25rem;
      box-shadow: 0 1px 2px rgba(0,0,0,0.04);
    }}
    .stat-label {{
      font-size: 0.78rem;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.05em;
      font-weight: 600;
    }}
    .stat-value {{
      font-size: 1.85rem;
      font-weight: 700;
      color: var(--uva-navy);
      margin-top: 0.2rem;
    }}
    .stat-sub {{
      font-size: 0.82rem;
      color: var(--muted);
      margin-top: 0.15rem;
    }}

    .filter-shell {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 12px;
      padding: 1.1rem 1.25rem;
      margin-bottom: 1.25rem;
      box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
      display: flex;
      flex-direction: column;
      gap: 0.9rem;
    }}
    .search-row {{
      display: flex;
      gap: 0.75rem;
      flex-wrap: wrap;
      align-items: center;
    }}
    .search-box {{
      position: relative;
      flex: 1;
      min-width: 260px;
      display: flex;
      align-items: center;
    }}
    .search-icon {{
      position: absolute;
      left: 0.9rem;
      color: var(--muted);
      pointer-events: none;
      font-size: 0.95rem;
    }}
    .search-box input {{
      width: 100%;
      padding: 0.68rem 2.3rem 0.68rem 2.45rem;
      border: 1px solid var(--border);
      border-radius: 9px;
      font-size: 0.95rem;
      background: #F8FAFC;
      color: var(--text);
      transition: border-color 0.15s ease, background 0.15s ease, box-shadow 0.15s ease;
    }}
    .search-box input:focus {{
      outline: none;
      background: #FFFFFF;
      border-color: var(--uva-navy);
      box-shadow: 0 0 0 3px rgba(35, 45, 75, 0.1);
    }}
    .clear-search {{
      position: absolute;
      right: 0.65rem;
      background: none;
      border: none;
      color: var(--muted);
      font-size: 1.15rem;
      cursor: pointer;
      padding: 0.15rem 0.35rem;
      border-radius: 4px;
      display: none;
    }}
    .clear-search:hover {{
      color: var(--text);
      background: #E2E8F0;
    }}
    .sort-wrap {{
      display: flex;
      align-items: center;
      gap: 0.45rem;
    }}
    .sort-wrap label {{
      font-size: 0.84rem;
      color: var(--muted);
      font-weight: 600;
      white-space: nowrap;
    }}
    .styled-select {{
      padding: 0.65rem 0.85rem;
      border: 1px solid var(--border);
      border-radius: 9px;
      font-size: 0.88rem;
      background: #F8FAFC;
      color: var(--text);
      font-weight: 500;
      cursor: pointer;
    }}
    .styled-select:focus {{
      outline: none;
      border-color: var(--uva-navy);
      background: #FFFFFF;
    }}

    .pills-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.45rem;
      align-items: center;
    }}
    .pill-btn {{
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      padding: 0.38rem 0.78rem;
      border-radius: 999px;
      border: 1px solid var(--border);
      background: #F8FAFC;
      color: #334155;
      font-size: 0.83rem;
      font-weight: 600;
      cursor: pointer;
      transition: all 0.14s ease;
    }}
    .pill-btn:hover {{
      border-color: #CBD5E1;
      background: #F1F5F9;
    }}
    .pill-btn.active {{
      background: var(--uva-navy);
      color: #FFFFFF;
      border-color: var(--uva-navy);
    }}
    .pill-count {{
      font-size: 0.74rem;
      padding: 0.05rem 0.42rem;
      border-radius: 999px;
      background: rgba(15, 23, 42, 0.08);
      color: inherit;
    }}
    .pill-btn.active .pill-count {{
      background: rgba(255, 255, 255, 0.2);
    }}

    .subfilter-row {{
      display: flex;
      flex-wrap: wrap;
      gap: 0.65rem;
      align-items: center;
      padding-top: 0.75rem;
      border-top: 1px solid var(--border);
    }}
    .toggle-chip {{
      display: inline-flex;
      align-items: center;
      gap: 0.4rem;
      padding: 0.42rem 0.8rem;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: #FFFFFF;
      color: #334155;
      font-size: 0.84rem;
      font-weight: 600;
      cursor: pointer;
      user-select: none;
      transition: all 0.14s ease;
    }}
    .toggle-chip:hover {{
      background: #F8FAFC;
    }}
    .toggle-chip.active {{
      background: var(--uva-orange-soft);
      border-color: var(--uva-orange);
      color: #9A3412;
    }}
    .reset-btn {{
      background: none;
      border: none;
      color: var(--uva-orange);
      font-size: 0.84rem;
      font-weight: 600;
      cursor: pointer;
      padding: 0.35rem 0.5rem;
      display: none;
    }}
    .reset-btn:hover {{
      text-decoration: underline;
    }}
    .results-count {{
      color: var(--muted);
      font-size: 0.86rem;
      margin-left: auto;
      font-weight: 600;
    }}

    .org-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fill, minmax(345px, 1fr));
      gap: 1rem;
    }}
    .empty-state {{
      grid-column: 1 / -1;
      background: var(--card);
      border: 1px dashed #CBD5E1;
      border-radius: 12px;
      padding: 2.5rem 1.5rem;
      text-align: center;
      color: var(--muted);
    }}
    .empty-state h3 {{
      margin: 0 0 0.4rem 0;
      color: var(--uva-navy);
    }}
    .org-card {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 1.25rem;
      display: flex;
      flex-direction: column;
      justify-content: space-between;
      transition: transform 0.12s ease, box-shadow 0.12s ease;
    }}
    .org-card:hover {{
      transform: translateY(-2px);
      box-shadow: 0 6px 16px rgba(15, 23, 42, 0.08);
    }}
    .card-top {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 0.5rem;
      margin-bottom: 0.55rem;
      flex-wrap: wrap;
    }}
    .badge {{
      display: inline-block;
      background: #FFF7ED;
      color: #C2410C;
      border: 1px solid #FFEDD5;
      font-size: 0.76rem;
      font-weight: 600;
      padding: 0.2rem 0.6rem;
      border-radius: 999px;
    }}
    .founded-pill {{
      font-size: 0.78rem;
      color: var(--muted);
      background: #F1F5F9;
      padding: 0.15rem 0.55rem;
      border-radius: 999px;
      font-weight: 600;
    }}
    .org-title {{
      margin: 0 0 0.45rem 0;
      font-size: 1.12rem;
      color: var(--uva-navy);
    }}
    .org-desc {{
      margin: 0 0 1rem 0;
      font-size: 0.91rem;
      color: #334155;
    }}
    .org-meta {{
      border-top: 1px solid var(--border);
      padding-top: 0.75rem;
      font-size: 0.84rem;
      color: var(--muted);
      display: flex;
      flex-wrap: wrap;
      gap: 0.8rem;
      align-items: center;
    }}
    .org-meta a {{
      color: var(--uva-orange);
      text-decoration: none;
      font-weight: 600;
      word-break: break-word;
    }}
    .org-meta a:hover {{
      text-decoration: underline;
    }}

    .charts-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(380px, 1fr));
      gap: 1.25rem;
      margin-bottom: 1.5rem;
    }}
    .panel {{
      background: var(--card);
      border: 1px solid var(--border);
      border-radius: 10px;
      padding: 1.25rem;
      margin-bottom: 1.5rem;
      box-shadow: 0 1px 2px rgba(0,0,0,0.04);
    }}
    .panel h2 {{
      margin: 0 0 0.35rem 0;
      font-size: 1.12rem;
      color: var(--uva-navy);
    }}
    .panel-sub {{
      margin: 0 0 1rem 0;
      font-size: 0.88rem;
      color: var(--muted);
    }}
    .table-wrap {{
      overflow-x: auto;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 0.9rem;
    }}
    th, td {{
      text-align: left;
      padding: 0.7rem 0.75rem;
      border-bottom: 1px solid var(--border);
    }}
    th {{
      color: var(--uva-navy);
      font-weight: 700;
      background: #F8FAFC;
    }}
    tr:hover td {{
      background: #F8FAFC;
    }}
    .partner-note {{
      background: #FFF7ED;
      border-left: 4px solid var(--uva-orange);
      padding: 0.9rem 1.1rem;
      border-radius: 6px;
      font-size: 0.9rem;
      color: #431407;
    }}
  </style>
</head>
<body>
  <header>
    <div class="container">
      <h1>UVA Community Service Organizations Hub</h1>
      <p>AI-verified student service organizations from Hoos Involved for students and community partners</p>
      <div class="nav-tabs" role="tablist">
        <button class="tab-btn active" data-tab="directory-page" role="tab">Organization Directory</button>
        <button class="tab-btn" data-tab="insights-page" role="tab">Partner Insights &amp; Data</button>
      </div>
    </div>
  </header>

  <main class="container">
    <section id="directory-page" class="page active">
      <div class="stats-grid">
        <div class="stat-card">
          <div class="stat-label">Verified Service Orgs</div>
          <div class="stat-value">{total_verified}</div>
          <div class="stat-sub">Out of {total_raw} in Service category</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Direct Email Contacts</div>
          <div class="stat-value">{with_email}</div>
          <div class="stat-sub">{(with_email / total_verified * 100) if total_verified else 0:.0f}% have listed emails</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">External Websites / Socials</div>
          <div class="stat-value">{with_website}</div>
          <div class="stat-sub">{(with_website / total_verified * 100) if total_verified else 0:.0f}% have external links</div>
        </div>
        <div class="stat-card">
          <div class="stat-label">Known Founding Years</div>
          <div class="stat-value">{with_year}</div>
          <div class="stat-sub">{(with_year / total_verified * 100) if total_verified else 0:.0f}% reported founding year</div>
        </div>
      </div>

      <div class="filter-shell">
        <div class="search-row">
          <div class="search-box">
            <span class="search-icon" aria-hidden="true">&#128269;</span>
            <input type="text" id="searchInput" placeholder="Search by organization name, mission keywords, or email..." />
            <button type="button" class="clear-search" id="clearSearchBtn" title="Clear search">&times;</button>
          </div>
          <div class="sort-wrap">
            <label for="sortSelect">Sort</label>
            <select id="sortSelect" class="styled-select">
              <option value="NAME_ASC">Name (A &ndash; Z)</option>
              <option value="YEAR_DESC">Newest Founded</option>
              <option value="YEAR_ASC">Oldest Founded</option>
            </select>
          </div>
        </div>

        <div class="pills-row" id="focusPills" role="group" aria-label="Filter by service focus">
          <button type="button" class="pill-btn active" data-focus="ALL">
            All Focus Areas <span class="pill-count">{total_verified}</span>
          </button>
          {focus_pills_html}
        </div>

        <div class="subfilter-row">
          <select id="decadeFilter" class="styled-select" aria-label="Filter by founding decade">
            <option value="ALL">All Founding Decades</option>
            {"".join(f'<option value="{html.escape(dec)}">{html.escape(dec)}</option>' for dec in decade_filter_options)}
          </select>

          <button type="button" class="toggle-chip" id="emailToggle" aria-pressed="false">
            &#9993; Has Email
          </button>
          <button type="button" class="toggle-chip" id="websiteToggle" aria-pressed="false">
            &#127760; Has Website
          </button>

          <button type="button" class="reset-btn" id="resetFiltersBtn">Reset all filters</button>
          <span class="results-count" id="resultsCount"></span>
        </div>
      </div>

      <div class="org-grid" id="orgGrid"></div>
    </section>

    <section id="insights-page" class="page">
      <div class="panel">
        <div class="partner-note">
          <strong>For Prospective Community Partners:</strong> Use this view to see which service focus areas have the deepest student organization capacity at UVA, how established the organizations are by founding decade, and which focus areas offer direct email and web channels for collaboration.
        </div>
      </div>

      <div class="charts-grid">
        <div class="panel">
          <h2>Organizations by Service Focus Area</h2>
          <p class="panel-sub">Distribution of AI-verified service clubs across primary impact areas</p>
          <canvas id="focusChart"></canvas>
        </div>
        <div class="panel">
          <h2>Founding Decade Distribution</h2>
          <p class="panel-sub">Organizational longevity across decades (where founding year is listed)</p>
          <canvas id="decadeChart"></canvas>
        </div>
      </div>

      <div class="panel">
        <h2>Focus Area Breakdown &amp; Partner Outreach Readiness</h2>
        <p class="panel-sub">Compare volume, longevity, and direct contact availability across each service category</p>
        <div class="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Service Focus Area</th>
                <th>Verified Orgs</th>
                <th>Share</th>
                <th>Median Founded</th>
                <th>With Email</th>
                <th>With Website</th>
              </tr>
            </thead>
            <tbody>
              {"".join(
                  f"<tr>"
                  f"<td><strong>{html.escape(row['focus'])}</strong></td>"
                  f"<td>{row['count']}</td>"
                  f"<td>{row['share']}</td>"
                  f"<td>{html.escape(row['median_year'])}</td>"
                  f"<td>{row['emails']}</td>"
                  f"<td>{row['websites']}</td>"
                  f"</tr>"
                  for row in focus_table_rows
              )}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  </main>

  <script>
    const ORGS = {safe_json_payload};
    const FOCUS_LABELS = {json.dumps(focus_labels)};
    const FOCUS_VALUES = {json.dumps(focus_values)};
    const DECADE_LABELS = {json.dumps(decade_labels)};
    const DECADE_VALUES = {json.dumps(decade_values)};

    const tabButtons = document.querySelectorAll(".tab-btn");
    const pages = document.querySelectorAll(".page");
    let chartsInitialized = false;

    function initCharts() {{
      if (chartsInitialized) return;
      chartsInitialized = true;

      new Chart(document.getElementById("focusChart"), {{
        type: "bar",
        data: {{
          labels: FOCUS_LABELS,
          datasets: [{{
            label: "Verified Organizations",
            data: FOCUS_VALUES,
            backgroundColor: "#232D4B",
            borderRadius: 6
          }}]
        }},
        options: {{
          indexAxis: "y",
          plugins: {{ legend: {{ display: false }} }},
          scales: {{ x: {{ beginAtZero: true, ticks: {{ precision: 0 }} }} }}
        }}
      }});

      new Chart(document.getElementById("decadeChart"), {{
        type: "bar",
        data: {{
          labels: DECADE_LABELS,
          datasets: [{{
            label: "Organizations Founded",
            data: DECADE_VALUES,
            backgroundColor: "#E57200",
            borderRadius: 6
          }}]
        }},
        options: {{
          plugins: {{ legend: {{ display: false }} }},
          scales: {{ y: {{ beginAtZero: true, ticks: {{ precision: 0 }} }} }}
        }}
      }});
    }}

    tabButtons.forEach(btn => {{
      btn.addEventListener("click", () => {{
        const targetId = btn.getAttribute("data-tab");
        tabButtons.forEach(b => b.classList.remove("active"));
        pages.forEach(p => p.classList.remove("active"));
        btn.classList.add("active");
        document.getElementById(targetId).classList.add("active");
        if (targetId === "insights-page") {{
          initCharts();
        }}
      }});
    }});

    let selectedFocus = "ALL";
    let requireEmail = false;
    let requireWebsite = false;

    const grid = document.getElementById("orgGrid");
    const searchInput = document.getElementById("searchInput");
    const clearSearchBtn = document.getElementById("clearSearchBtn");
    const sortSelect = document.getElementById("sortSelect");
    const decadeFilter = document.getElementById("decadeFilter");
    const emailToggle = document.getElementById("emailToggle");
    const websiteToggle = document.getElementById("websiteToggle");
    const resetFiltersBtn = document.getElementById("resetFiltersBtn");
    const resultsCount = document.getElementById("resultsCount");
    const focusPillButtons = document.querySelectorAll("#focusPills .pill-btn");

    function escapeHtml(str) {{
      return String(str || "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");
    }}

    function safeHref(url) {{
      if (!url) return "";
      const trimmed = String(url).trim();
      return /^https?:\\/\\//i.test(trimmed) ? trimmed : `https://${{trimmed.replace(/^\\/+/, "")}}`;
    }}

    function getDecade(org) {{
      const yr = Number(org.founding_year);
      if (!Number.isInteger(yr) || yr < 1819 || yr > 2026) return null;
      return `${{Math.floor(yr / 10) * 10}}s`;
    }}

    function updateFilterControlsUI() {{
      const hasQuery = searchInput.value.trim().length > 0;
      clearSearchBtn.style.display = hasQuery ? "block" : "none";

      const isFiltered =
        hasQuery ||
        selectedFocus !== "ALL" ||
        decadeFilter.value !== "ALL" ||
        requireEmail ||
        requireWebsite;
      resetFiltersBtn.style.display = isFiltered ? "inline-block" : "none";
    }}

    function renderCards() {{
      updateFilterControlsUI();
      const query = searchInput.value.trim().toLowerCase();
      const selectedDecade = decadeFilter.value;
      const sortMode = sortSelect.value;

      const filtered = ORGS.filter(org => {{
        const focus = org.service_focus || "Other / General Service";
        const decade = getDecade(org);
        const extUrl = safeHref(org.external_url);

        if (selectedFocus !== "ALL" && focus !== selectedFocus) return false;
        if (selectedDecade !== "ALL" && decade !== selectedDecade) return false;
        if (requireEmail && !org.contact_email) return false;
        if (requireWebsite && !extUrl) return false;

        if (query) {{
          const haystack = [
            org.name,
            org.clean_description,
            focus,
            org.contact_email,
            org.founding_year
          ].join(" ").toLowerCase();
          if (!haystack.includes(query)) return false;
        }}
        return true;
      }});

      filtered.sort((a, b) => {{
        if (sortMode === "YEAR_DESC") {{
          const ay = Number(a.founding_year) || -Infinity;
          const by = Number(b.founding_year) || -Infinity;
          return by - ay || a.name.localeCompare(b.name);
        }}
        if (sortMode === "YEAR_ASC") {{
          const ay = Number(a.founding_year) || Infinity;
          const by = Number(b.founding_year) || Infinity;
          return ay - by || a.name.localeCompare(b.name);
        }}
        return a.name.localeCompare(b.name);
      }});

      resultsCount.textContent = `Showing ${{filtered.length}} of ${{ORGS.length}} organizations`;

      if (filtered.length === 0) {{
        grid.innerHTML = `
          <div class="empty-state">
            <h3>No matching service organizations</h3>
            <p>Try clearing your search terms or resetting the active filters.</p>
          </div>
        `;
        return;
      }}

      grid.innerHTML = filtered.map(org => {{
        const focus = org.service_focus || "Other / General Service";
        const hoosUrl = `https://virginia.campuslabs.com/engage/organization/${{encodeURIComponent(org.website_key)}}`;
        const yearPill = org.founding_year
          ? `<span class="founded-pill">Est. ${{escapeHtml(org.founding_year)}}</span>`
          : "";
        const extUrl = safeHref(org.external_url);
        const extLink = extUrl
          ? `<a href="${{escapeHtml(extUrl)}}" target="_blank" rel="noopener">Website ↗</a>`
          : "";
        const emailLink = org.contact_email
          ? `<a href="mailto:${{escapeHtml(org.contact_email)}}">${{escapeHtml(org.contact_email)}}</a>`
          : "";

        return `
          <article class="org-card">
            <div>
              <div class="card-top">
                <span class="badge">${{escapeHtml(focus)}}</span>
                ${{yearPill}}
              </div>
              <h3 class="org-title">${{escapeHtml(org.name)}}</h3>
              <p class="org-desc">${{escapeHtml(org.clean_description)}}</p>
            </div>
            <div class="org-meta">
              <a href="${{hoosUrl}}" target="_blank" rel="noopener">Hoos Involved ↗</a>
              ${{extLink}}
              ${{emailLink}}
            </div>
          </article>
        `;
      }}).join("");
    }}

    searchInput.addEventListener("input", renderCards);
    clearSearchBtn.addEventListener("click", () => {{
      searchInput.value = "";
      searchInput.focus();
      renderCards();
    }});
    sortSelect.addEventListener("change", renderCards);
    decadeFilter.addEventListener("change", renderCards);

    focusPillButtons.forEach(btn => {{
      btn.addEventListener("click", () => {{
        focusPillButtons.forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        selectedFocus = btn.getAttribute("data-focus");
        renderCards();
      }});
    }});

    emailToggle.addEventListener("click", () => {{
      requireEmail = !requireEmail;
      emailToggle.classList.toggle("active", requireEmail);
      emailToggle.setAttribute("aria-pressed", String(requireEmail));
      renderCards();
    }});

    websiteToggle.addEventListener("click", () => {{
      requireWebsite = !requireWebsite;
      websiteToggle.classList.toggle("active", requireWebsite);
      websiteToggle.setAttribute("aria-pressed", String(requireWebsite));
      renderCards();
    }});

    resetFiltersBtn.addEventListener("click", () => {{
      searchInput.value = "";
      selectedFocus = "ALL";
      decadeFilter.value = "ALL";
      sortSelect.value = "NAME_ASC";
      requireEmail = false;
      requireWebsite = false;

      focusPillButtons.forEach(b => {{
        b.classList.toggle("active", b.getAttribute("data-focus") === "ALL");
      }});
      emailToggle.classList.remove("active");
      emailToggle.setAttribute("aria-pressed", "false");
      websiteToggle.classList.remove("active");
      websiteToggle.setAttribute("aria-pressed", "false");
      renderCards();
    }});

    renderCards();
  </script>
</body>
</html>
"""

    with open("index.html", "w", encoding="utf-8") as f:
        f.write(html_content)

    print(f"Generated index.html with {total_verified} verified organizations.")


if __name__ == "__main__":
    main()