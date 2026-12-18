# LogLens — Implementation Plan

Complete milestones sequentially. Do not start the next milestone until the current one is verified.

## M1 — Project foundation
- Create the minimal folder structure.
- Configure dependencies and Git exclusions.
- Create a basic runnable Streamlit application.

## M2 — Dataset and log parser
- Prepare documented public demo data.
- Implement supported log and CSV parsing.
- Validate and normalize records.
- Report rejected records.
- Add parser tests.

## M3 — Analytics engine
- Implement filtering, KPIs and aggregations.
- Add analytics tests.

## M4 — Machine learning engine
- Aggregate requests into five-minute windows.
- Engineer numerical features.
- Implement Isolation Forest.
- Implement K-Means and distance-based detection.
- Implement PCA visualization data.
- Add deterministic ML tests.

## M5 — Streamlit foundation and Home
- Implement navigation and shared session state.
- Implement upload and demo data loading.
- Implement processing feedback and error states.

## M6 — Analytics page
- Connect real analytics results.
- Add filters, charts, tables and CSV export.

## M7 — Anomalies page
- Connect real ML results.
- Add anomaly timeline, investigation, PCA and export.

## M8 — Visual design
- Apply Rosé Pine Dawn and Ristretto themes.
- Add typography, logo and favicon.
- Refine spacing and components using Figma references.

## M9 — Testing and review
- Run automated tests.
- Verify complete user journeys.
- Review privacy, correctness and maintainability.

## M10 — Power BI and documentation
- Export the cleaned public dataset.
- Create the Power BI dashboard.
- Document setup, architecture, algorithms and limitations.

## M11 — Deployment
- Prepare reproducible deployment dependencies.
- Push approved changes to GitHub.
- Deploy on Streamlit Community Cloud.
- Verify the public application.

## M11.1 — About page
- Add About to the existing navigation.
- Use the original shared layout, with the footer aligned to the About page width.

## Definition of done

A user can upload a supported HTTP access log or select demo data, inspect real analytics, execute anomaly detection, investigate flagged time windows and export results.

Both themes work.

Tests pass.

The application is publicly accessible.

The student can explain the implementation and its limitations.
