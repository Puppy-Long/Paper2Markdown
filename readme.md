# Paper2Markdown v0.2.0

Paper2Markdown converts an academic PDF into structured Markdown. The pipeline
uses MinerU for PDF extraction, rebuilds the article hierarchy, and uses
DeepSeek to infer subsection nesting and produce factual summaries. It then:

1. extracts titles from the paper's references;
2. ranks cited titles against the source paper;
3. selects the top 10 unique cited works and retrieves the top 10 unique
   OpenAlex-related works;
4. attempts to retrieve open-access PDFs through publication URLs and Unpaywall;
5. parses and summarizes retrieved papers;
6. extracts and matches research questions;
7. reconstructs comparable research chains; and
8. exports the summary, comparison tables, results, discussion, and remaining
   relevant research as Markdown.

The browser interface restores the v0.1.0 landing page and ARTICLE/NOTES
two-column workspace. Credentials appear in NOTES only after a PDF is selected.

## Security and file layout

- MinerU and DeepSeek credentials are entered only after a PDF is selected.
- Credentials are passed to one background task and are not written to disk.
- There are no default tokens or API keys in the source code.
- Uploaded PDFs, logs, parsed images, status files, intermediate JSON, and
  generated Markdown are stored under `runtime/runs/`.
- `runtime/`, `.env`, PDFs, logs, archives, caches, and parsed images are ignored
  by Git.

## Requirements

- Python 3.11 or newer
- A MinerU API token
- A DeepSeek API key

No desktop application or database is required.

## Install and run

The shortest setup is one PowerShell command:

```powershell
.\start.ps1
```

The script creates a local virtual environment when needed, installs only the
Python packages declared by this project, and starts the web server. If script
execution is disabled on the machine, use the manual commands below:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e .
paper2markdown
```

Then open <http://127.0.0.1:8000>.

Select a PDF, enter the MinerU token and DeepSeek API key, and click
**Start**. Progress is shown in the browser. When the run finishes,
the Markdown can be previewed and downloaded.

## Configuration

Non-secret settings use environment variables prefixed with `P2M_`. Copy
`.env.example` to `.env` only when configuration changes are needed.

Common settings:

- `P2M_HOST` and `P2M_PORT`
- `P2M_DEEPSEEK_MODEL`
- `P2M_REQUEST_TIMEOUT_SECONDS`
- `P2M_REQUEST_MAX_RETRIES`
- `P2M_REQUEST_BACKOFF_SECONDS`
- `P2M_BYPASS_SYSTEM_PROXIES`; defaults to `true` to avoid broken system proxy
  settings causing MinerU/DeepSeek connection failures. Set it to `false` only
  when the network must use `HTTP_PROXY` or `HTTPS_PROXY`.
- `P2M_MINERU_POLL_INTERVAL_SECONDS`
- `P2M_MINERU_MAX_POLL_ATTEMPTS`
- `P2M_PIPELINE_CONCURRENCY`
- `P2M_REFERENCE_SIMILARITY_THRESHOLD`
- `P2M_COMPARISON_THRESHOLD`
- `P2M_RELATED_WORK_LIMIT`
- `P2M_MAX_RELEVANT_PAPERS`
- `P2M_SIMILAR_PAPER_CONCURRENCY`
- `P2M_PDF_DOWNLOAD_TIMEOUT_SECONDS`
- `P2M_CONTACT_EMAIL` for optional OpenAlex/Unpaywall metadata requests

Do not place credentials in `.env`; the web form intentionally supplies them
per run.

## Development

Install test dependencies and run:

```powershell
python -m pip install -e ".[test]"
pytest
```

The Python package follows the `sources/paper2markdown` layout. API routes,
application orchestration, domain models, providers, storage, Pydantic schemas,
and processing services are separated by responsibility.
