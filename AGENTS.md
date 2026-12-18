# LogLens — Development Instructions

## Project overview

LogLens is a minimalistic server log analytics and anomaly detection web application combining Python, AIML and DMBI.

The developer is an MCA student who must understand, maintain and explain the complete implementation.

## Technology stack

- Python 3.12
- Streamlit
- Pandas
- NumPy
- Scikit-learn
- Plotly
- Pytest
- uv
- Git and GitHub

## Product scope

Exactly four website pages:

1. Home: upload and parse logs or load a demo dataset.
2. Analytics: explore server traffic, HTTP errors, endpoints and structured logs.
3. Anomalies: detect unusual time windows using machine learning and investigate related requests.
4. About: explain the project, methods, data provenance, limitations and author.

Supported input formats:

- Apache/Nginx Common and Combined HTTP access log formats.
- Compatible NASA HTTP access logs.
- Structured CSV with documented columns.

Machine learning:

- Isolation Forest for anomaly detection.
- K-Means for behavior clustering and distance-based anomaly detection.
- PCA for two-dimensional visualization.

## Design requirements

Follow docs/design.md and the supplied Figma reference screenshots.

- Omarchy-inspired minimalistic design.
- Rosé Pine Dawn light theme.
- Ristretto dark theme.
- JetBrains Mono and IBM Plex Sans typography.
- Native Streamlit components wherever possible.
- Minimal custom CSS.
- No animations, gradients, shadows or decorative imagery.

## Coding standards

- Prefer simple functions over unnecessary classes.
- Use meaningful variable and function names.
- Add type hints to public functions.
- Write short, useful docstrings.
- Keep business logic separate from Streamlit UI.
- Use readable Python rather than clever one-liners.
- Avoid duplicated logic.
- Add comments only where they improve understanding.
- Handle expected errors explicitly.
- Do not silently discard invalid data.
- Do not fabricate metrics, model results or test results.

## Architecture restrictions

Do not introduce:

- React or JavaScript frameworks.
- FastAPI, Flask or Django.
- Databases.
- Authentication.
- Docker or Kubernetes.
- External AI APIs.
- Unnecessary design patterns or abstraction layers.
- Additional product features without approval.

## Development workflow

Before implementing a milestone:

1. Read AGENTS.md and PLAN.md.
2. Inspect relevant existing files.
3. Explain the proposed implementation briefly.
4. Modify only files necessary for the current milestone.

After implementation:

1. Run relevant tests.
2. Fix failures within the current scope.
3. Explain the files changed.
4. Explain the important code and data flow in beginner-friendly language.
5. Provide commands and manual verification steps.
6. Report actual test results and remaining limitations.
7. Stop and wait for approval before starting another milestone.

Do not commit, push or deploy without explicit approval.

Do not claim a feature works unless it has been verified.

Keep the project simple enough for one student to understand and maintain.
