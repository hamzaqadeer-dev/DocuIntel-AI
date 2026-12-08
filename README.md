# DocuIntel AI v0.3

**Local-first PDF search and retrieval-augmented question answering**

A Python portfolio project by Hamza Qadeer. Each installation runs independently on the user's own computer. No central application server, paid API key, or developer-hosted service is required.

## What's new in v0.3

- Multi-year comparison of a supported metric or category with charts and a table in the UI.
- Same-table, same-year category share calculations with both source rows.
- Page-aware reconstruction of overlapping passages and extraction of explicit causal statements for recognized sales categories.
- Conservative handling of incomplete comparisons and unsupported category-share calculations.
- Still local-first; no paid API needed. These deterministic handlers are limited to recognized table layouts and query patterns; they are not unrestricted reasoning.

## Earlier improvements (v0.2)

- Layout-aware extraction of certain year-column financial tables, with explicit year labels and source pages.
- Supported calculations: net profit margin, current ratio, year-over-year changes and explicit recurring/setup fees.
- Unavailable-year handling for supported financial metrics; a missing table is not proof that all information is absent.
- Limited query aliases (including several Roman Urdu terms); not general multilingual understanding.
- Optional hybrid retrieval combines lexical and local embedding results with reciprocal rank fusion.
- Short evidence previews for questions without a verified deterministic answer.

This is a prototype, not audited financial analysis software. Table recognition is heuristic and does not cover all layouts, units, currencies, scans or conflicting documents. Always inspect the cited source before relying on a result. Generated local-model answers remain drafts; citation formatting is not factual verification. No uploaded PDFs are bundled in the source distribution.

## Capabilities

- Upload and index multiple text-based PDF documents.
- Search locally using BM25-style keyword retrieval, even without an AI model.
- Optional hybrid retrieval with Sentence Transformers and FAISS.
- Optional retrieval-augmented answer generation using a downloaded local Ollama model.
- Inspect evidence passages with document names and PDF page numbers.
- Session-local conversation history, workspace reset and a dark-mode Streamlit interface.
- Fallback to retrieved passages if generation is unavailable or fails the citation-format check.

## Architecture

```mermaid
flowchart TD
    A[PDF documents] --> B[Local PDF extraction]
    B --> C[Page-aware text chunks]
    C --> D[Keyword index]
    C --> E[Optional local semantic index]
    Q[User question] --> D
    Q --> E
    D --> F[Retrieved evidence]
    E --> F
    F --> G[Passages and page citations]
    F --> H[Optional local Ollama model]
    H --> I[Generated draft with source references]
```

## Windows quick start

1. Install Python 3.11 or 3.12 (recommended), with the Windows Python launcher, from [python.org](https://www.python.org/downloads/). Python 3.13 may also work depending on the optional packages available for your system.
2. Download and extract this repository, then double-click `setup.bat`. The first installation requires internet access to download Python packages.
3. Double-click `start.bat` and open `http://127.0.0.1:8501` in a browser. The server binds to loopback only. Leave the terminal open while using the software.

Upload one or more text-based PDFs, click **Index documents**, and type a question. Default mode can return structured financial facts, supported calculations and short evidence previews. Unsupported question types still use evidence retrieval rather than unrestricted AI generation.

## Optional semantic search

Run `setup-semantic.bat`, restart the app, choose **Hybrid search (optional)**, and index your documents. The first run downloads the public `sentence-transformers/all-MiniLM-L6-v2` embedding model. Subsequent runs can use cached weights. This model is primarily suited to English text. Keyword mode is still available if the model cannot load.

## Optional local answer generation

Install [Ollama](https://ollama.com/download) on your own computer and download a compatible local model. For example:

```bash
ollama pull qwen2.5:1.5b
```

Ensure Ollama is running locally, enable **Generate answers with local Ollama**, and enter the downloaded model name. Do not select a cloud model or enable remote Ollama access. The app sends requests only to `127.0.0.1:11434` and rejects model names containing `cloud`; this does not independently verify the Ollama service's own settings. Model quality, download size and speed depend on the hardware and chosen model.

## macOS / Linux manual setup

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1 --browser.gatherUsageStats false
```

For optional semantic search: `python -m pip install -r requirements-semantic.txt`.

## Privacy and limitations

- Uploaded documents are processed in local application memory. The application does not intentionally upload PDF contents to a remote API or save uploaded PDFs to disk. Browser, OS and local service behavior is outside the application's control.
- Default keyword search does not need any external model. Optional package/model downloads need internet access. No subscription is required for the default setup or locally downloaded open-weight models, but electricity, internet and hardware costs still apply.
- The app binds to loopback by default. It is not an authenticated multi-user web service and should not be exposed on a public network.
- Supported input: text-based PDFs, up to 10 files, 25 MB/file, 300 pages/file and 4,000 chunks/workspace. Scanned PDFs require OCR separately. Password-protected PDFs are unsupported.
- Search can miss relevant information. Generated answers may still hallucinate or misinterpret sources. Citation checks validate reference numbers, not the factual entailment of the answer. Always inspect the actual passages.
- Conversation history displays previous questions and answers; retrieval treats each question independently rather than performing conversational query rewriting.
- This is an MVP / portfolio project, not a production-ready SaaS or a security-audited product.

## Project layout

```text
app.py                     Streamlit user interface
engine.py                  PDF extraction, retrieval and local AI integration
requirements.txt           Core dependencies
requirements-semantic.txt  Optional vector-search dependencies
setup.bat                  Windows installer
setup-semantic.bat         Optional semantic installer
start.bat                  Local launcher
.streamlit/config.toml     Local server and theme configuration
tests/test_engine.py       Core automated tests
.github/workflows/tests.yml Optional GitHub Actions core test workflow
```

## Verification

Run from the project directory in an activated environment:

```bash
python -m unittest discover -s tests -v
```

Eight core tests passed twice during package preparation: PDF page mapping, blank-page handling, keyword retrieval, no-match handling, duplicate handling, invalid input, valid/invalid citation handling, and no-source API suppression. Ollama tests use mocks. Python source compilation passed. The Streamlit interface, actual embedding model, FAISS and live Ollama inference were not exercised in the preparation environment. Windows installation scripts have not been executed on Windows. Dependency ranges have not been resolved or locked in a clean environment.

## Developer

Hamza Qadeer — [GitHub profile](https://github.com/ch2103350-ops)

## v0.2 verification

Run `python -m unittest discover -s tests -v` in the project virtual environment. The deterministic engine tests include a synthetic report using unrelated values. The supplied Apple 2024 report and sample document were separately used for regression checks; they are not distributed in this repository. Live Ollama, downloaded embedding models, Windows launch scripts, and Streamlit UI require end-to-end verification on a compatible installation.
