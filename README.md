# AI-Powered Cloud Cost Optimizer

This Python CLI takes a plain-English project description and produces a structured project profile, one month of synthetic cloud billing, and a cost optimization report. The LLM extracts the profile, simulates the bill, and proposes savings. Python validates those outputs and calculates the report totals.

## Setup

Use Python 3.10 or newer and an API key for an OpenAI-compatible provider. The included configuration example uses AI Credits.

```sh
python -m venv .venv
```

Activate the environment with `source .venv/bin/activate` on macOS or Linux, or `.venv\Scripts\Activate.ps1` in Windows PowerShell. Then install the dependencies.

```sh
python -m pip install -r requirements.txt
```

If you do not have a `.env` file, copy `.env.example` to `.env` and set `LLM_API_KEY`. Set `LLM_MODEL` and `LLM_BASE_URL` to match that provider. Git ignores `.env`.

## Run

```sh
python cost_optimizer.py
```

1. **Enter a new project description.** Include the workload, monthly INR budget, technologies, and operating requirements. End the description with a blank line.
2. **Run Complete Cost Analysis.** Extract the profile, generate synthetic billing and recommendations, and print the cost and savings summary.
3. **View Recommendations.** Show each recommendation’s savings, risk, effort, providers, and steps.
4. **Export Report.** Save the latest report as `exported_report.json` and `exported_report.html`. Open the HTML file in a browser to read or print it.
5. Enter **0** to exit.

To try the included example, start with option **2**. The [food delivery description](project_description.txt) specifies 10,000 monthly users, a ₹50,000 monthly budget, a Node.js backend, PostgreSQL, object storage, and uptime monitoring.

### Demo

The [two-minute silent walkthrough](demo/Cloud_Cost_Optimizer_Demo.mp4) shows screenshots of the running CLI and the exported HTML report, with on-screen captions for each step. To follow the sample offline, choose **3** to view recommendations and **4** to export the report.

### Provider-specific billing

The default run generates a cloud-agnostic bill. For provider-specific billing, select a mode when starting the CLI, then choose **2**.

```sh
python cost_optimizer.py --billing-provider azure
python cost_optimizer.py --billing-provider gcp
```

Azure mode models Central India (`centralindia`), and GCP mode models Mumbai (`asia-south1`). Each line identifies the provider and its cloud product, while the cost report groups spending by the same five service categories in every mode. Both modes simulate billing and leave the recommendations multi-cloud. [Azure regions](https://learn.microsoft.com/azure/reliability/availability-zones-region-support), [Google Cloud regions](https://cloud.google.com/about/locations/)

## Outputs

| File | Contents |
| --- | --- |
| [project_profile.json](project_profile.json) | Project name, description, budget, technology stack, and non-functional requirements |
| [mock_billing.json](mock_billing.json) | 12–20 synthetic records across compute, database, storage, networking, and monitoring |
| [cost_optimization_report.json](cost_optimization_report.json) | Monthly costs, budget variance, 6–10 recommendations, estimated savings, and projected monthly cost |

The included sample came from a live GPT-6 Luna run through AI Credits. It estimates ₹23,866.00 in monthly spend against a ₹50,000.00 budget, with ₹1,946.00 in potential monthly savings.

Budget variance is monthly cost minus budget. A positive value indicates an overage. Each recommendation identifies the billed resources it affects. Its savings cannot exceed the cost of those resources. The summary counts only the largest estimated savings per service so it does not add overlapping alternatives. High-impact recommendations are counted options that save at least 10% of the original monthly bill. The data and savings are estimates for this exercise.

The CLI validates all three LLM responses against the JSON Schema Draft 2020-12 definitions in [schemas.py](schemas.py). Python checks rules that depend on multiple records, such as matching the billing month, covering all five service categories, and bounding savings by affected resource costs. Invalid JSON or validation failures receive up to two corrective retries. The CLI saves the output files after all three LLM stages succeed.

The included AI Credits configuration uses `openai/gpt-6-luna`, which successfully completed a live end-to-end validation on December 22, 2026. The same run with GPT-OSS encountered a provider HTTP 500 during billing generation. If your configured model returns an HTTP error, check provider status or choose another available model that supports structured JSON output in `.env`, then rerun option **2**.

## Tests

```sh
python -m unittest -v
```

Tests cover cost and budget calculations, overlap handling, response retries, provider-specific billing, savings limits, and safe HTML export. They run offline with mocked LLM responses.

## Tools Used

- ChatGPT (OpenAI) assisted with the implementation, prompts, validation, tests, and documentation.
- The configured LLM via AI Credits generates the structured profile, synthetic billing, and recommendations.
