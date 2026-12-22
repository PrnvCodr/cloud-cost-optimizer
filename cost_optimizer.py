"""Run the cloud cost optimizer through a console menu."""

import argparse
import json
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path
from tempfile import NamedTemporaryFile

from llm import BILLING_PROVIDERS, extract_profile, generate_billing, recommend
from report_html import render_html

ROOT = Path(__file__).resolve().parent
DESCRIPTION_PATH = ROOT / "project_description.txt"
PROFILE_PATH = ROOT / "project_profile.json"
BILLING_PATH = ROOT / "mock_billing.json"
REPORT_PATH = ROOT / "cost_optimization_report.json"
EXPORT_PATH = ROOT / "exported_report.json"
HTML_EXPORT_PATH = ROOT / "exported_report.html"


def save_json(path, data):
    content = json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    save_text(path, content)


def save_text(path, content):
    output = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    temporary_path = Path(output.name)
    try:
        with output:
            output.write(content)
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)


def enter_description():
    print("Describe the project and include its monthly budget in INR.")
    print("Press Enter on a blank line when finished.")
    lines = []
    while (line := input()).strip():
        lines.append(line)
    if not lines:
        raise ValueError("Enter a project description.")
    DESCRIPTION_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Saved {DESCRIPTION_PATH.name}.")


def analyze(profile, billing):
    if not 12 <= len(billing) <= 20:
        raise ValueError('Expected 12–20 billing records')
    months = {r['month'] for r in billing}
    if len(months) != 1:
        raise ValueError('Use one billing month for monthly budget comparison')
    costs = defaultdict(Decimal)
    for record in billing:
        try:
            cost = Decimal(str(record['cost_inr']))
        except InvalidOperation:
            raise ValueError('Invalid cost') from None
        if not cost.is_finite() or cost < 0:
            raise ValueError('Invalid cost')
        costs[record['service']] += cost
    try:
        budget = Decimal(str(profile['budget_inr_per_month']))
    except InvalidOperation:
        raise ValueError('Invalid budget') from None
    if not budget.is_finite() or budget <= 0:
        raise ValueError('Budget must be positive')
    total = sum(costs.values(), Decimal(0))
    ranked_costs = sorted(costs.items(), key=lambda item: item[1], reverse=True)
    return {
        'total_monthly_cost': float(total),
        'budget': float(budget),
        'budget_variance': float(total - budget),
        'is_over_budget': total > budget,
        'service_costs': {service: float(cost) for service, cost in costs.items()},
        'high_cost_services': {service: float(cost) for service, cost in ranked_costs[:3]},
    }

def summarize(analysis, recommendations):
    """Count at most one option per service because those options may overlap."""
    best_by_service = {}
    for item in recommendations:
        service = item['service']
        previous = best_by_service.get(service)
        if previous is None or item['potential_savings'] > previous['potential_savings']:
            best_by_service[service] = item

    selected = list(best_by_service.values())
    savings_values = [Decimal(str(item['potential_savings'])) for item in selected]
    savings = sum(savings_values, Decimal(0))
    total = Decimal(str(analysis['total_monthly_cost']))
    budget = Decimal(str(analysis['budget']))
    projected = total - savings
    return {
        'total_potential_savings': float(savings),
        'savings_percentage': float(round(savings / total * 100, 2)) if total else 0,
        'projected_monthly_cost': float(projected),
        'projected_budget_variance': float(projected - budget),
        'recommendations_count': len(recommendations),
        'high_impact_recommendations': sum(value >= total * Decimal('0.10') for value in savings_values),
        'counted_recommendations': [item['title'] for item in selected],
        'savings_method': 'The largest estimated savings per service is counted once.',
        'billing_source': 'Synthetic',
    }


def run_pipeline(billing_provider="generic"):
    if not DESCRIPTION_PATH.is_file():
        raise ValueError("Enter a project description with option 1 first.")

    print("Extracting the project profile ...", flush=True)
    profile = extract_profile(DESCRIPTION_PATH.read_text(encoding="utf-8"))
    print("Generating synthetic billing ...", flush=True)
    billing = generate_billing(profile, billing_provider)
    analysis = analyze(profile, billing)
    print("Generating recommendations ...", flush=True)
    recommendations = recommend(profile, billing, analysis)

    report = {
        "project_name": profile["name"],
        "billing_month": billing[0]["month"],
        "billing_provider": billing[0].get("cloud_provider", "Cloud-agnostic"),
        "analysis": analysis,
        "recommendations": recommendations,
        "summary": summarize(analysis, recommendations),
    }
    save_json(PROFILE_PATH, profile)
    save_json(BILLING_PATH, billing)
    save_json(REPORT_PATH, report)
    return report


def load_report():
    if not REPORT_PATH.is_file():
        raise ValueError("Run a complete cost analysis with option 2 first.")
    return json.loads(REPORT_PATH.read_text(encoding="utf-8"))


def print_summary(report):
    analysis = report['analysis']
    summary = report['summary']
    provider = report.get("billing_provider", "Cloud-agnostic")
    print(f"\n{report['project_name']} | {report['billing_month']} | {provider} synthetic billing")
    print(f"Monthly cost: INR {analysis['total_monthly_cost']:,.2f}")
    print(f"Monthly budget: INR {analysis['budget']:,.2f}")
    print(f"Budget variance: INR {analysis['budget_variance']:+,.2f}")
    print(f"Estimated monthly savings: INR {summary['total_potential_savings']:,.2f}")
    print(f"Projected monthly cost: INR {summary['projected_monthly_cost']:,.2f}")
    print("Monthly cost by service:")
    for service, cost in analysis['service_costs'].items():
        print(f"  {service}: INR {cost:,.2f}")


def view_recommendations():
    report = load_report()
    print_summary(report)
    for item in report["recommendations"]:
        print(f"\n{item['title']} | {item['service']}")
        print(f"Estimated savings: INR {item['potential_savings']:,.2f}/month")
        print(f"Effort: {item['implementation_effort']} | Risk: {item['risk_level']}")
        print("Providers: " + ", ".join(item["cloud_providers"]))
        print(item["description"])
        for index, step in enumerate(item["steps"], start=1):
            print(f"  {index}. {step}")


def main(billing_provider="generic"):
    while True:
        print("\n1. Enter a new project description")
        print("2. Run Complete Cost Analysis")
        print("3. View Recommendations")
        print("4. Export Report (JSON and HTML)")
        print("0. Exit")
        try:
            choice = input("Choice: ").strip()
            if choice == "0":
                return
            if choice == "1":
                enter_description()
            elif choice == "2":
                print_summary(run_pipeline(billing_provider))
                print(f"Saved {REPORT_PATH.name}.")
            elif choice == "3":
                view_recommendations()
            elif choice == "4":
                report = load_report()
                html = render_html(report)
                save_json(EXPORT_PATH, report)
                save_text(HTML_EXPORT_PATH, html)
                print(f"Exported {EXPORT_PATH.name} and {HTML_EXPORT_PATH.name}.")
            else:
                print("Choose 1, 2, 3, 4, or 0.")
        except (EOFError, KeyboardInterrupt):
            print()
            return
        except (OSError, RuntimeError, ValueError, KeyError, TypeError) as error:
            print(f"Error: {error}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AI-powered cloud cost optimizer")
    parser.add_argument(
        "--billing-provider", choices=("generic", *BILLING_PROVIDERS), default="generic",
        help="provider profile for synthetic billing (default: generic)",
    )
    main(parser.parse_args().billing_provider)
