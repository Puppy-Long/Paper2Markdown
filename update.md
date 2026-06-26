# v0.2.0

- Rebuilt the former `Source/Step*` scripts as the `paper2markdown` Python package.
- Added unified, non-secret Pydantic Settings.
- Added versioned Pydantic schemas for run status and intermediate artifacts.
- Moved all run data, PDFs, logs, parsed images, and generated files to `runtime/`.
- Removed embedded API credentials and changed the UI to request them per run.
- Added a FastAPI web interface, modular pipeline, tests, and packaging metadata.
- Restored the v0.1.0 landing page and ARTICLE/NOTES glass-panel workspace.
- Restored semantic search through cited-title ranking and OpenAlex related works.
- Added open-access PDF retrieval, similar-paper parsing and summarization,
  research-question matching, research-chain reconstruction, and comparison export.
