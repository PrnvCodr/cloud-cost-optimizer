"""Render a stand-alone HTML version of a saved optimization report."""

from html import escape


def render_html(report):
    project = escape(report["project_name"])
    month = escape(report["billing_month"])
    provider = escape(report.get("billing_provider", "Cloud-agnostic"))
    analysis = report["analysis"]
    summary = report["summary"]
    counted = set(summary["counted_recommendations"])
    metrics = (
        ("Monthly cost", analysis["total_monthly_cost"]),
        ("Monthly budget", analysis["budget"]),
        ("Budget variance", analysis["budget_variance"]),
        ("Estimated savings", summary["total_potential_savings"]),
        ("Projected monthly cost", summary["projected_monthly_cost"]),
    )
    totals_html = "".join(
        f"<div><dt>{label}</dt><dd>₹{amount:,.2f}</dd></div>" for label, amount in metrics
    )
    rows = "".join(
        f'<tr><th scope="row">{escape(service)}</th><td>₹{amount:,.2f}</td></tr>'
        for service, amount in analysis["service_costs"].items()
    )

    recommendations = []
    for item in report["recommendations"]:
        title = escape(item["title"])
        service = escape(item["service"])
        risk = escape(item["risk_level"])
        effort = escape(item["implementation_effort"])
        providers = escape(", ".join(item["cloud_providers"]))
        description = escape(item["description"])
        steps = "".join(f"<li>{escape(step)}</li>" for step in item["steps"])
        status = "Included in savings estimate" if item["title"] in counted else "Alternative option"
        recommendations.append(f"""
        <article>
          <h3>{title}</h3>
          <p class="meta">{service} · {providers} · {status}</p>
          <p><strong>₹{item["potential_savings"]:,.2f} per month</strong> · Risk: {risk} · Effort: {effort}</p>
          <p>{description}</p>
          <ol>{steps}</ol>
        </article>""")

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{project} — Cloud Cost Report</title>
  <style>
    body {{ margin: 0; color: #172733; background: #f4f7f8; font: 16px/1.6 system-ui, sans-serif; }}
    main {{ max-width: 62rem; margin: auto; padding: clamp(1rem, 4vw, 3rem); }}
    h1, h2, h3 {{ line-height: 1.25; margin-bottom: .5rem; }}
    header {{ border-bottom: 3px solid #28695b; padding-bottom: 1rem; }}
    .meta, dt {{ color: #465b68; }}
    dl {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(10rem, 1fr)); gap: .75rem; }}
    dl div, article {{ padding: 1rem; background: white; border: 1px solid #cbd7dc; border-radius: .5rem; }}
    dd {{ margin: 0; font-size: 1.25rem; font-weight: 650; }}
    table {{ width: 100%; border-collapse: collapse; background: white; }}
    th, td {{ text-align: left; padding: .65rem 1rem; border-bottom: 1px solid #cbd7dc; }}
    thead {{ background: #e2eeeb; }}
    td, thead th:last-child {{ text-align: right; }}
    article {{ margin-block: .75rem; }}
    article h3 {{ margin-top: 0; }}
    li + li {{ margin-top: .35rem; }}
    @media print {{ body {{ background: white; }} article {{ break-inside: avoid; }} }}
  </style>
</head>
<body>
<main>
  <header>
    <h1>{project}</h1>
    <p class="meta">Cloud cost report · {month} · {provider} · Synthetic billing</p>
  </header>
  <section aria-labelledby="summary">
    <h2 id="summary">Monthly summary</h2>
    <dl>{totals_html}</dl>
    <p>{escape(summary["savings_method"])}</p>
  </section>
  <section aria-labelledby="costs">
    <h2 id="costs">Cost by service</h2>
    <table>
      <thead><tr><th scope="col">Service</th><th scope="col">Monthly INR cost</th></tr></thead>
      <tbody>{rows}</tbody>
    </table>
  </section>
  <section aria-labelledby="recommendations">
    <h2 id="recommendations">Recommendations</h2>
    {''.join(recommendations)}
  </section>
</main>
</body>
</html>
"""
