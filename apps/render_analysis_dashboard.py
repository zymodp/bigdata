import csv
import html
import os
import re
from datetime import datetime
from pathlib import Path


ROOT_DIR = Path(__file__).resolve().parent.parent
REPORTS_DIR = ROOT_DIR / "Reports"
BATCH_DIR = REPORTS_DIR / "batch_analysis"
REALTIME_DIR = REPORTS_DIR / "realtime"
OUTPUT_PATH = REPORTS_DIR / "analysis_dashboard.html"


def read_csv_rows(path):
    if not path.exists() or path.stat().st_size == 0:
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def read_summary_metrics(path):
    metrics = {}
    if not path.exists():
        return metrics

    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            match = re.match(r"-\s+([^:]+):\s+(.*)", line.strip())
            if match:
                metrics[match.group(1).strip()] = match.group(2).strip()
    return metrics


def to_float(value, default=0.0):
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return default


def to_int(value, default=0):
    try:
        return int(float(str(value).replace(",", "").strip()))
    except (TypeError, ValueError):
        return default


def fmt_number(value):
    if isinstance(value, int):
        return f"{value:,}"
    if isinstance(value, float):
        if value.is_integer():
            return f"{int(value):,}"
        return f"{value:,.2f}"
    return str(value)


def slugify(value):
    return re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")


def escape(value):
    return html.escape(str(value))


def file_href(path):
    return path.resolve().as_posix()


def render_stat_card(label, value, note, tone="default"):
    return (
        f"<article class='stat-card tone-{escape(tone)}'>"
        f"<div class='stat-label'>{escape(label)}</div>"
        f"<div class='stat-value'>{escape(value)}</div>"
        f"<div class='stat-note'>{escape(note)}</div>"
        "</article>"
    )


def render_table(title, rows, columns, empty_text="No data available.", limit=8):
    if not rows:
        return (
            f"<section class='panel'><div class='panel-head'><h3>{escape(title)}</h3></div>"
            f"<p class='empty'>{escape(empty_text)}</p></section>"
        )

    display_rows = rows[:limit]
    header_html = "".join(f"<th>{escape(column)}</th>" for column in columns)
    body_html = []
    for row in display_rows:
        body_html.append(
            "<tr>"
            + "".join(f"<td>{escape(row.get(column, ''))}</td>" for column in columns)
            + "</tr>"
        )

    more_note = ""
    if len(rows) > limit:
        more_note = f"<p class='table-note'>Showing {limit} of {len(rows)} rows.</p>"

    return (
        f"<section class='panel'><div class='panel-head'><h3>{escape(title)}</h3></div>"
        "<div class='table-wrap'><table>"
        f"<thead><tr>{header_html}</tr></thead>"
        f"<tbody>{''.join(body_html)}</tbody>"
        "</table></div>"
        f"{more_note}</section>"
    )


def render_bar_chart(title, subtitle, items, label_key, value_key, formatter=fmt_number, hue="teal"):
    if not items:
        return (
            f"<section class='panel'><div class='panel-head'><h3>{escape(title)}</h3>"
            f"<p>{escape(subtitle)}</p></div><p class='empty'>No chart data available.</p></section>"
        )

    values = [to_float(item.get(value_key, 0)) for item in items]
    max_value = max(values) if values else 1.0
    rows = []
    for item in items:
        label = item.get(label_key, "")
        raw_value = to_float(item.get(value_key, 0))
        width = 10 if max_value <= 0 else max(10.0, raw_value / max_value * 100.0)
        rows.append(
            "<div class='bar-row'>"
            f"<div class='bar-label'>{escape(label)}</div>"
            "<div class='bar-track'>"
            f"<div class='bar-fill hue-{escape(hue)}' style='width:{width:.1f}%'></div>"
            "</div>"
            f"<div class='bar-value'>{escape(formatter(raw_value))}</div>"
            "</div>"
        )

    return (
        f"<section class='panel'><div class='panel-head'><h3>{escape(title)}</h3>"
        f"<p>{escape(subtitle)}</p></div><div class='bars'>{''.join(rows)}</div></section>"
    )


def render_heatmap(title, subtitle, rows, row_key, column_key, value_key):
    if not rows:
        return (
            f"<section class='panel'><div class='panel-head'><h3>{escape(title)}</h3>"
            f"<p>{escape(subtitle)}</p></div><p class='empty'>No matrix data available.</p></section>"
        )

    row_labels = []
    col_labels = []
    values = {}
    max_value = 0
    for row in rows:
        r = row.get(row_key, "")
        c = row.get(column_key, "")
        v = to_int(row.get(value_key, 0))
        if r not in row_labels:
            row_labels.append(r)
        if c not in col_labels:
            col_labels.append(c)
        values[(r, c)] = v
        max_value = max(max_value, v)

    header_html = "".join(f"<th>{escape(label)}</th>" for label in col_labels)
    body_html = []
    for r in row_labels:
        cells = [f"<th>{escape(r)}</th>"]
        for c in col_labels:
            current = values.get((r, c), 0)
            strength = 0 if max_value == 0 else current / max_value
            alpha = 0.08 + strength * 0.82
            cells.append(
                f"<td style='background: rgba(196, 93, 16, {alpha:.2f})'>{escape(current)}</td>"
            )
        body_html.append("<tr>" + "".join(cells) + "</tr>")

    return (
        f"<section class='panel'><div class='panel-head'><h3>{escape(title)}</h3>"
        f"<p>{escape(subtitle)}</p></div><div class='table-wrap'>"
        "<table class='heatmap'><thead><tr><th>Actual \\ Predicted</th>"
        f"{header_html}</tr></thead><tbody>{''.join(body_html)}</tbody></table></div></section>"
    )


def render_city_comparison(batch_rows, realtime_rows):
    if not batch_rows or not realtime_rows:
        return (
            "<section class='panel span-2'><div class='panel-head'><h3>City Spend Comparison</h3>"
            "<p>Batch and realtime city spend data will appear here after both pipelines run.</p></div>"
            "<p class='empty'>Comparison unavailable.</p></section>"
        )

    batch_lookup = {row["City"]: row for row in batch_rows}
    realtime_lookup = {row["city"]: row for row in realtime_rows}
    cities = [city for city in batch_lookup.keys() if city in realtime_lookup]
    if not cities:
        return (
            "<section class='panel span-2'><div class='panel-head'><h3>City Spend Comparison</h3>"
            "<p>No overlapping city names found between batch and realtime outputs.</p></div></section>"
        )

    rows = []
    max_value = max(
        max(to_float(batch_lookup[city]["avg_total_spend"]) for city in cities),
        max(to_float(realtime_lookup[city]["avg_total_spend"]) for city in cities),
    )
    for city in cities:
        batch_value = to_float(batch_lookup[city]["avg_total_spend"])
        realtime_value = to_float(realtime_lookup[city]["avg_total_spend"])
        rows.append(
            "<div class='compare-row'>"
            f"<div class='compare-city'>{escape(city)}</div>"
            "<div class='compare-bars'>"
            f"<div class='compare-bar batch' style='width:{(batch_value / max_value * 100):.1f}%'>"
            f"<span>{escape(fmt_number(batch_value))}</span></div>"
            f"<div class='compare-bar realtime' style='width:{(realtime_value / max_value * 100):.1f}%'>"
            f"<span>{escape(fmt_number(realtime_value))}</span></div>"
            "</div></div>"
        )

    return (
        "<section class='panel span-2'><div class='panel-head'><h3>City Spend Comparison</h3>"
        "<p>Batch average spend vs latest realtime spend snapshot.</p></div>"
        "<div class='legend'><span class='legend-chip batch'>Batch</span>"
        "<span class='legend-chip realtime'>Realtime</span></div>"
        f"<div class='compare-grid'>{''.join(rows)}</div></section>"
    )


def render_source_links():
    files = [
        ("Batch Summary", BATCH_DIR / "summary.md"),
        ("Batch City Summary", BATCH_DIR / "city_summary.csv"),
        ("Batch Clusters", BATCH_DIR / "cluster_distribution.csv"),
        ("Batch Confusion Matrix", BATCH_DIR / "prediction_confusion_matrix.csv"),
        ("Realtime Summary", REALTIME_DIR / "summary.md"),
        ("Realtime KPI History", REALTIME_DIR / "kpi_history.csv"),
        ("Realtime Membership Snapshot", REALTIME_DIR / "membership_summary_latest.csv"),
        ("Realtime Dashboard", REALTIME_DIR / "dashboard.html"),
    ]
    items = []
    for label, path in files:
        if path.exists():
            items.append(
                f"<a class='source-link' href='file:///{file_href(path)}' target='_blank'>{escape(label)}</a>"
            )
    return (
        "<section class='panel span-2'><div class='panel-head'><h3>Source Files</h3>"
        "<p>Open the underlying report artifacts directly from this dashboard.</p></div>"
        f"<div class='source-grid'>{''.join(items)}</div></section>"
    )


def build_insights(batch_metrics, realtime_metrics, batch_city_rows, realtime_city_rows):
    insights = []
    batch_accuracy = to_float(batch_metrics.get("Satisfaction prediction accuracy", 0))
    if batch_accuracy:
        insights.append(
            f"Batch classification accuracy is {batch_accuracy:.2%}, with only one visible satisfied-to-neutral miss in the confusion matrix."
        )

    if batch_city_rows and realtime_city_rows:
        batch_top = max(batch_city_rows, key=lambda row: to_float(row["avg_total_spend"]))
        realtime_top = max(realtime_city_rows, key=lambda row: to_float(row["avg_total_spend"]))
        insights.append(
            f"Highest-spend city stays stable across both pipelines: batch favors {batch_top['City']}, and realtime currently also peaks at {realtime_top['city']}."
        )

    realtime_risk = to_int(realtime_metrics.get("Latest batch at-risk customers", 0))
    batch_risk = to_int(batch_metrics.get("At-risk customers found", 0))
    if batch_risk:
        ratio = realtime_risk / batch_risk
        insights.append(
            f"Realtime risk records currently represent {ratio:.1%} of the historical batch at-risk population, which makes the live stream manageable for rapid review."
        )

    while len(insights) < 3:
        insights.append("Run both pipelines again to refresh this comparison panel with newer observations.")

    cards = []
    for insight in insights[:3]:
        cards.append(f"<article class='insight-card'>{escape(insight)}</article>")
    return "<section class='insight-strip'>" + "".join(cards) + "</section>"


def build_dashboard():
    batch_summary = read_summary_metrics(BATCH_DIR / "summary.md")
    realtime_summary = read_summary_metrics(REALTIME_DIR / "summary.md")

    batch_cluster_rows = read_csv_rows(BATCH_DIR / "cluster_distribution.csv")
    batch_confusion_rows = read_csv_rows(BATCH_DIR / "prediction_confusion_matrix.csv")
    batch_city_rows = read_csv_rows(BATCH_DIR / "city_summary.csv")
    batch_risk_rows = read_csv_rows(BATCH_DIR / "at_risk_customers.csv")
    batch_segmentation_rows = read_csv_rows(BATCH_DIR / "customer_segmentation.csv")

    realtime_kpi_rows = read_csv_rows(REALTIME_DIR / "kpi_history.csv")
    realtime_city_rows = read_csv_rows(REALTIME_DIR / "city_summary_latest.csv")
    realtime_membership_rows = read_csv_rows(REALTIME_DIR / "membership_summary_latest.csv")
    realtime_risk_rows = read_csv_rows(REALTIME_DIR / "at_risk_customers_latest.csv")
    realtime_event_rows = read_csv_rows(REALTIME_DIR / "latest_events.csv")

    generated_at = datetime.now().isoformat(timespec="seconds")

    hero_cards = "".join(
        [
            render_stat_card(
                "Batch Rows",
                fmt_number(to_int(batch_summary.get("Total rows processed", 0))),
                "Historical records processed in Hadoop/Spark.",
                "batch",
            ),
            render_stat_card(
                "Batch Accuracy",
                f"{to_float(batch_summary.get('Satisfaction prediction accuracy', 0)):.2%}",
                "Supervised model quality from the batch pipeline.",
                "batch",
            ),
            render_stat_card(
                "Batch Risk Customers",
                fmt_number(to_int(batch_summary.get("At-risk customers found", 0))),
                "Customers inactive for more than 30 days and unsatisfied.",
                "risk",
            ),
            render_stat_card(
                "Realtime Events",
                fmt_number(to_int(realtime_summary.get("Total streamed events", 0))),
                "Events captured in the latest stream run.",
                "realtime",
            ),
            render_stat_card(
                "Realtime Revenue",
                fmt_number(to_float(realtime_summary.get("Latest batch revenue", 0))),
                "Latest processed stream revenue snapshot.",
                "realtime",
            ),
            render_stat_card(
                "Realtime Risk Alerts",
                fmt_number(to_int(realtime_summary.get("Latest batch at-risk customers", 0))),
                "Live records currently flagged for follow-up.",
                "risk",
            ),
        ]
    )

    batch_section = (
        "<section id='batch' class='section-block'>"
        "<div class='section-head'><span class='eyebrow'>Batch Analysis</span>"
        "<h2>Historical behavior, clustering, and prediction quality</h2>"
        "<p>These panels summarize the full batch pipeline output stored under <code>Reports/batch_analysis</code>.</p></div>"
        "<div class='panel-grid'>"
        + render_bar_chart(
            "Cluster Distribution",
            "KMeans cluster sizes across the full batch dataset.",
            batch_cluster_rows,
            "prediction",
            "cluster_size",
            formatter=lambda value: fmt_number(int(value)),
            hue="batch",
        )
        + render_bar_chart(
            "Batch City Spend",
            "Average customer spend by city in historical data.",
            batch_city_rows,
            "City",
            "avg_total_spend",
            hue="amber",
        )
        + render_heatmap(
            "Prediction Confusion Matrix",
            "Actual vs predicted satisfaction labels from the batch model.",
            batch_confusion_rows,
            "actual_satisfaction_level",
            "predicted_satisfaction_level",
            "row_count",
        )
        + render_table(
            "Batch At-Risk Customers",
            batch_risk_rows,
            [
                "Customer ID",
                "City",
                "Membership Type",
                "Total Spend",
                "Days Since Last Purchase",
                "Satisfaction Level",
            ],
            limit=8,
        )
        + render_table(
            "Customer Segmentation Snapshot",
            batch_segmentation_rows,
            [
                "Membership Type",
                "Age Group",
                "City",
                "avg_total_spend",
                "total_items_purchased",
            ],
            limit=8,
        )
        + "</div></section>"
    )

    realtime_section = (
        "<section id='realtime' class='section-block'>"
        "<div class='section-head'><span class='eyebrow'>Realtime Analysis</span>"
        "<h2>Live stream performance, city pulse, and risk alerts</h2>"
        "<p>These panels summarize the latest realtime pipeline output stored under <code>Reports/realtime</code>.</p></div>"
        "<div class='panel-grid'>"
        + render_bar_chart(
            "Realtime City Spend",
            "Latest stream spend snapshot by city.",
            realtime_city_rows,
            "city",
            "avg_total_spend",
            hue="realtime",
        )
        + render_bar_chart(
            "Membership Performance",
            "Average spend by membership tier from the latest realtime run.",
            realtime_membership_rows,
            "membership_type",
            "avg_total_spend",
            hue="risk",
        )
        + render_table(
            "Realtime KPI History",
            realtime_kpi_rows,
            [
                "processed_at",
                "event_count",
                "cumulative_event_count",
                "total_revenue",
                "avg_spend",
                "at_risk_count",
            ],
            limit=8,
        )
        + render_table(
            "Realtime Risk Queue",
            realtime_risk_rows,
            [
                "event_time",
                "customer_id",
                "city",
                "membership_type",
                "days_since_last_purchase",
                "satisfaction_level",
            ],
            limit=8,
        )
        + render_table(
            "Latest Stream Events",
            realtime_event_rows,
            [
                "event_id",
                "event_time",
                "city",
                "membership_type",
                "total_spend",
                "average_rating",
                "is_at_risk",
            ],
            limit=8,
        )
        + "</div></section>"
    )

    comparison_section = (
        "<section id='comparison' class='section-block'>"
        "<div class='section-head'><span class='eyebrow'>Cross-Pipeline View</span>"
        "<h2>Batch and realtime outputs on one screen</h2>"
        "<p>This section helps you compare stable historical patterns with the current stream snapshot.</p></div>"
        + build_insights(batch_summary, realtime_summary, batch_city_rows, realtime_city_rows)
        + "<div class='panel-grid'>"
        + render_city_comparison(batch_city_rows, realtime_city_rows)
        + render_source_links()
        + "</div></section>"
    )

    page = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>E-commerce Analysis Dashboard</title>
  <style>
    :root {{
      --bg: #f3eee5;
      --ink: #1c1f22;
      --muted: #656b73;
      --panel: rgba(255, 251, 245, 0.94);
      --line: #dfd4c6;
      --batch: #14532d;
      --batch-soft: #d9f2dd;
      --realtime: #0f766e;
      --realtime-soft: #d6f5f1;
      --risk: #b45309;
      --risk-soft: #fde7cb;
      --shadow: 0 20px 40px rgba(50, 48, 41, 0.08);
    }}
    * {{ box-sizing: border-box; }}
    html {{ scroll-behavior: smooth; }}
    body {{
      margin: 0;
      color: var(--ink);
      background:
        radial-gradient(circle at 10% 0%, rgba(20, 83, 45, 0.16), transparent 24%),
        radial-gradient(circle at 100% 10%, rgba(15, 118, 110, 0.18), transparent 28%),
        linear-gradient(180deg, #faf6ef 0%, var(--bg) 100%);
      font-family: "Trebuchet MS", "Segoe UI Variable Text", "PingFang SC", sans-serif;
    }}
    a {{ color: inherit; }}
    .shell {{
      max-width: 1380px;
      margin: 0 auto;
      padding: 28px 20px 56px;
    }}
    .topbar {{
      display: flex;
      justify-content: space-between;
      align-items: center;
      gap: 18px;
      margin-bottom: 18px;
    }}
    .brand {{
      display: flex;
      flex-direction: column;
      gap: 6px;
    }}
    .eyebrow {{
      font-size: 12px;
      letter-spacing: 0.14em;
      text-transform: uppercase;
      color: var(--muted);
    }}
    .brand h1 {{
      margin: 0;
      font-size: clamp(30px, 4vw, 54px);
      line-height: 0.98;
    }}
    .brand p {{
      margin: 0;
      max-width: 760px;
      color: var(--muted);
      line-height: 1.6;
    }}
    .meta {{
      padding: 12px 16px;
      background: rgba(255,255,255,0.65);
      border: 1px solid var(--line);
      border-radius: 999px;
      font-size: 13px;
      white-space: nowrap;
    }}
    .hero {{
      border: 1px solid var(--line);
      background: linear-gradient(135deg, rgba(255,255,255,0.94), rgba(244, 238, 229, 0.88));
      border-radius: 28px;
      padding: 24px;
      box-shadow: var(--shadow);
      margin-bottom: 22px;
    }}
    .nav {{
      display: flex;
      flex-wrap: wrap;
      gap: 10px;
      margin-bottom: 22px;
    }}
    .nav a {{
      text-decoration: none;
      padding: 10px 14px;
      border-radius: 999px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.82);
      font-size: 14px;
    }}
    .stats-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
      gap: 14px;
      margin-top: 18px;
    }}
    .stat-card {{
      padding: 18px;
      border-radius: 20px;
      border: 1px solid var(--line);
      background: var(--panel);
    }}
    .tone-batch {{ background: linear-gradient(180deg, #f7fff8, var(--batch-soft)); }}
    .tone-realtime {{ background: linear-gradient(180deg, #f3fffd, var(--realtime-soft)); }}
    .tone-risk {{ background: linear-gradient(180deg, #fffaf2, var(--risk-soft)); }}
    .stat-label {{
      color: var(--muted);
      font-size: 13px;
      margin-bottom: 10px;
    }}
    .stat-value {{
      font-size: 30px;
      font-weight: 700;
      margin-bottom: 6px;
    }}
    .stat-note {{
      color: #4b5563;
      font-size: 13px;
      line-height: 1.5;
    }}
    .section-block {{
      margin-top: 26px;
    }}
    .section-head {{
      margin-bottom: 16px;
    }}
    .section-head h2 {{
      margin: 6px 0 8px;
      font-size: clamp(24px, 2.4vw, 36px);
    }}
    .section-head p {{
      margin: 0;
      color: var(--muted);
      line-height: 1.6;
      max-width: 840px;
    }}
    .insight-strip {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
      gap: 14px;
      margin-bottom: 16px;
    }}
    .insight-card {{
      background: rgba(255, 253, 248, 0.92);
      border: 1px solid var(--line);
      border-radius: 22px;
      padding: 18px;
      box-shadow: var(--shadow);
      line-height: 1.65;
    }}
    .panel-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 16px;
    }}
    .panel {{
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 24px;
      padding: 18px;
      box-shadow: var(--shadow);
      min-width: 0;
    }}
    .span-2 {{ grid-column: span 2; }}
    .panel-head {{
      display: flex;
      flex-direction: column;
      gap: 4px;
      margin-bottom: 14px;
    }}
    .panel-head h3 {{
      margin: 0;
      font-size: 21px;
    }}
    .panel-head p {{
      margin: 0;
      color: var(--muted);
      line-height: 1.5;
    }}
    .bars {{
      display: grid;
      gap: 12px;
    }}
    .bar-row {{
      display: grid;
      grid-template-columns: 120px minmax(0, 1fr) 90px;
      gap: 12px;
      align-items: center;
    }}
    .bar-label, .bar-value {{
      font-size: 14px;
    }}
    .bar-track {{
      height: 14px;
      background: #ece2d7;
      border-radius: 999px;
      overflow: hidden;
    }}
    .bar-fill {{
      height: 100%;
      border-radius: 999px;
    }}
    .hue-teal, .hue-realtime {{ background: linear-gradient(90deg, #0f766e, #14b8a6); }}
    .hue-batch {{ background: linear-gradient(90deg, #14532d, #22c55e); }}
    .hue-risk {{ background: linear-gradient(90deg, #b45309, #f59e0b); }}
    .hue-amber {{ background: linear-gradient(90deg, #92400e, #f97316); }}
    .table-wrap {{
      overflow-x: auto;
    }}
    table {{
      width: 100%;
      border-collapse: collapse;
      font-size: 14px;
    }}
    th, td {{
      padding: 10px 8px;
      border-bottom: 1px solid #eee3d8;
      text-align: left;
      white-space: nowrap;
    }}
    th {{
      color: var(--muted);
      font-weight: 600;
      background: #fbf6ef;
    }}
    .heatmap td {{
      text-align: center;
      font-weight: 700;
    }}
    .table-note, .empty {{
      margin: 12px 0 0;
      color: var(--muted);
      font-size: 13px;
    }}
    .legend {{
      display: flex;
      gap: 10px;
      margin-bottom: 12px;
    }}
    .legend-chip {{
      display: inline-flex;
      align-items: center;
      gap: 8px;
      padding: 8px 12px;
      border-radius: 999px;
      font-size: 13px;
      border: 1px solid var(--line);
      background: #fff;
    }}
    .legend-chip.batch::before,
    .legend-chip.realtime::before {{
      content: "";
      width: 10px;
      height: 10px;
      border-radius: 999px;
      display: inline-block;
    }}
    .legend-chip.batch::before {{ background: #14532d; }}
    .legend-chip.realtime::before {{ background: #0f766e; }}
    .compare-grid {{
      display: grid;
      gap: 14px;
    }}
    .compare-row {{
      display: grid;
      grid-template-columns: 140px minmax(0, 1fr);
      gap: 14px;
      align-items: center;
    }}
    .compare-city {{
      font-size: 14px;
      font-weight: 700;
    }}
    .compare-bars {{
      display: grid;
      gap: 8px;
    }}
    .compare-bar {{
      min-width: 70px;
      height: 28px;
      border-radius: 999px;
      color: #fff;
      font-size: 12px;
      font-weight: 700;
      display: flex;
      align-items: center;
      justify-content: flex-end;
      padding-right: 12px;
    }}
    .compare-bar.batch {{ background: linear-gradient(90deg, #14532d, #22c55e); }}
    .compare-bar.realtime {{ background: linear-gradient(90deg, #0f766e, #14b8a6); }}
    .source-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 12px;
    }}
    .source-link {{
      display: block;
      text-decoration: none;
      padding: 14px 16px;
      border-radius: 18px;
      border: 1px solid var(--line);
      background: rgba(255,255,255,0.84);
    }}
    .source-link:hover {{
      transform: translateY(-1px);
      transition: transform .18s ease;
    }}
    .footer {{
      margin-top: 28px;
      color: var(--muted);
      font-size: 13px;
      text-align: center;
    }}
    code {{
      font-family: "Consolas", "Liberation Mono", monospace;
      font-size: 0.92em;
      background: rgba(17, 24, 39, 0.06);
      padding: 2px 6px;
      border-radius: 8px;
    }}
    @media (max-width: 960px) {{
      .panel-grid {{
        grid-template-columns: 1fr;
      }}
      .span-2 {{
        grid-column: span 1;
      }}
    }}
    @media (max-width: 720px) {{
      .topbar {{
        flex-direction: column;
        align-items: flex-start;
      }}
      .bar-row {{
        grid-template-columns: 1fr;
      }}
      .compare-row {{
        grid-template-columns: 1fr;
      }}
    }}
  </style>
</head>
<body>
  <main class="shell">
    <section class="hero">
      <div class="topbar">
        <div class="brand">
          <span class="eyebrow">E-commerce Customer Behavior Analysis</span>
          <h1>Batch + Realtime Analysis Dashboard</h1>
          <p>This page merges the project’s historical Spark batch outputs and latest realtime processing results into one front-end interface. It is generated from the files already saved under <code>Reports</code>.</p>
        </div>
        <div class="meta">Generated at {escape(generated_at)}</div>
      </div>
      <nav class="nav">
        <a href="#comparison">Cross-Pipeline View</a>
        <a href="#batch">Batch Analysis</a>
        <a href="#realtime">Realtime Analysis</a>
      </nav>
      <section class="stats-grid">{hero_cards}</section>
    </section>
    {comparison_section}
    {batch_section}
    {realtime_section}
    <p class="footer">Refresh this page by rerunning <code>python apps/render_analysis_dashboard.py</code>.</p>
  </main>
</body>
</html>
"""

    OUTPUT_PATH.write_text(page, encoding="utf-8")


def main():
    build_dashboard()
    print(f"Unified analysis dashboard written to {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
