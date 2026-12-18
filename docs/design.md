# LogLens — Complete Website Design Specification

## 1. Product identity

Product name: LogLens

Tagline: See beyond the logs.

Product description: Intelligent server log analytics and anomaly detection.

LogLens is a lightweight developer utility that converts raw HTTP access logs into structured data, meaningful operational analytics and machine learning-based anomaly detection.

The primary users are software developers, backend engineers, system administrators and technical students.

Design a real, functional developer tool, not a generic commercial SaaS template.

## 2. Design references

Study these websites for visual inspiration:

https://omarchy.org/

https://plugins.omarchy.org/

Adopt their minimalistic developer-oriented personality, technical typography, restrained components, consistent theme system, clean layouts and purposeful whitespace.

Do not copy their logos, branding, content or exact layouts.

Create an original visual identity for LogLens.

## 3. Design philosophy

The website should feel:

- Minimalistic.
- Technical.
- Warm and comfortable.
- Professional.
- Functional.
- Open-source oriented.
- Carefully designed by a developer.

Use relatively square components, thin borders, consistent spacing and strong typography.

Do not use gradients, glassmorphism, shadows, neon effects, animations, parallax, decorative backgrounds or excessive rounded corners.

Do not use stock photographs, people illustrations, robot illustrations or generic AI imagery.

## 4. Logo and branding

Create one original geometric logo combining the concept of server log lines and a magnifying lens.

Keep the logo simple, recognizable and suitable for small sizes.

Create four variations:

- Light theme wordmark.
- Dark theme wordmark.
- Light theme icon.
- Dark theme icon.

Prepare SVG exportable assets and a 32 × 32 favicon.

Use LogLens as the wordmark.

Do not create separate logos for algorithms or academic subjects.

## 5. Typography

Use two font families:

JetBrains Mono:
- Logo.
- Page headings.
- Technical labels.
- KPI values.
- Raw log content.
- Navigation labels where appropriate.

IBM Plex Sans:
- Body text.
- Descriptions.
- Form labels.
- Help messages.
- Tables.

Typography scale:

- Homepage headline: 44–48 px, bold.
- Page heading: 28 px, semibold.
- Section heading: 20 px, semibold.
- Card heading: 14 px, medium.
- KPI value: 30–32 px, semibold.
- Body text: 15–16 px.
- Navigation: 14 px.
- Table content: 13–14 px.
- Metadata: 12 px.
- Raw logs: 12–13 px.

Maintain comfortable line heights and clear visual hierarchy.

## 6. Theme system

Create exactly two themes using Figma color variables and semantic tokens.

### Light theme — Rosé Pine Dawn

- Page background: #FAF4ED
- Card surface: #FFFAF3
- Secondary surface: #F2E9E1
- Primary text: #575279
- Secondary text: #797593
- Muted decorative color: #9893A5
- Border: #DFD5CC
- Primary action: #286983
- Request chart: #56949F
- Success: #286983
- Warning: #986514
- Error and anomaly: #B4637A
- ML visualization: #907AA9
- Additional chart accent: #D7827E

### Dark theme — Ristretto

- Page background: #2C2525
- Card surface: #211B1B
- Secondary surface: #3D2F2A
- Primary text: #E6D9DB
- Secondary text: #C3B7B8
- Muted decorative color: #72696A
- Border: #514343
- Primary action: #F38D70
- Request chart: #85DACC
- Success: #ADDA78
- Warning: #F9CC6C
- Error and anomaly: #FD6883
- ML visualization: #A8A9EB

Both themes must share identical layouts, spacing, component structures and content.

Ensure sufficient contrast for all text, interactive controls and charts. Adjust semantic colors when necessary to meet WCAG AA accessibility requirements.

Do not rely on color alone to communicate errors or anomalies.

## 7. Layout system

Use desktop-first responsive design.

Reference frames:

- Desktop: 1440 px.
- Tablet: 768 px.
- Mobile: 390 px.

Use a 12-column desktop grid.

Homepage content maximum width: approximately 960 px.

Dashboard content maximum width: approximately 1280 px.

Use:

- Desktop margins of 48–64 px.
- Mobile margins of 16 px.
- Spacing based on multiples of 4 and 8 px.
- Section spacing of 32–48 px.
- Component spacing of 8–16 px.
- Card padding of 16–24 px.
- Corner radius of 4–6 px.
- Thin 1 px borders.
- No shadows.
- No animations.

Use Figma Auto Layout for reusable and responsive components.

## 8. Website architecture

The application has four pages.

1. Home.
2. Analytics.
3. Anomalies.
4. About.

Do not create login, registration, pricing, account settings, team management, admin panels or unrelated pages.

This is an on-demand historical log analysis application, not a live server monitoring platform.

## 9. Global header

Create a compact horizontal header.

Left:
- LogLens icon.
- LogLens wordmark.

Navigation:
- Home.
- Analytics.
- Anomalies.
- About.

Right:
- Theme selection affordance.
- GitHub repository icon.

Use a thin bottom border.

Indicate the active navigation item using the primary accent and a subtle underline.

Keep the header compact.

The actual application may use Streamlit's native theme menu, so the custom theme affordance must not be essential to the layout.

## 10. Global footer

Create a minimal footer with:

- LogLens.
- Version v1.0.
- Documentation link.
- Dataset source link.
- GitHub link.

Secondary text:

Built with Python, machine learning and open-source tools.

Do not add a newsletter, social media links, large sitemap or marketing content.

## 11. Page 1 — Home

Purpose: introduce the product and allow users to upload logs immediately.

### Hero section

Eyebrow:

HTTP LOG ANALYTICS / MACHINE LEARNING

Headline:

See beyond the logs.

Description:

Turn raw server logs into meaningful insights. Understand traffic, investigate errors and discover unusual server behavior.

Keep the hero compact and centered.

### Upload section

Create a bordered drag-and-drop upload area.

Include:

- Upload icon.
- Drop your access log here.
- Browse files button.
- Supported formats: Apache, compatible Nginx, NASA HTTP logs and structured CSV.
- File extensions: LOG, TXT, CSV.
- Proposed upload limit: 25 MB.

Below the upload area:

Don't have a log file?

Try demo dataset.

### Example log preview

Create a minimal terminal-style text component.

Title: example\_access.log

Example abbreviated records:

10:30:00 GET /products 200 2048

10:30:01 GET /search 404 128

10:30:02 POST /orders 201 512

Use JetBrains Mono and semantic status colors.

Clearly indicate that these are illustrative abbreviated records.

### How it works

Create three compact sections:

Parse — Structure raw HTTP access logs.

Analyze — Understand server activity and request patterns.

Detect — Discover unusual behavior using machine learning.

Use simple outline icons.

### Privacy note

Use sanitized logs. Avoid uploading credentials, personal information or sensitive production data.

### Upload states

Design the following states:

- Empty upload area.
- File selected with filename and size.
- Processing.
- Successful parsing.
- Partial success with rejected records.
- Unsupported or invalid file.

After successful processing, show a clear Continue to analytics action.

Do not use animated illustrations.

## 12. Page 2 — Analytics

Purpose: present operational insights from the processed dataset.

Page title: Server analytics.

Subtitle: Explore request activity, HTTP responses and endpoint statistics.

### Dataset information

Show:

- Filename.
- File size.
- Dataset time range.
- Number of valid records.
- Number of rejected records.
- Change file action.

### Filters

Provide compact controls for:

- Date range.
- HTTP method.
- HTTP status class.

Use native-style select inputs and date controls.

### KPI cards

Create four KPI cards:

- Total requests: 24,680.
- HTTP errors: 486.
- Error rate: 1.97%.
- Data transferred: 428 MB.

These values are illustrative design placeholders.

Do not show percentage changes unless a valid comparison period exists.

### Chart 1 — Request activity

Create a full-width time-series line chart.

Use the theme's request chart color.

Include:

- Time axis.
- Request count axis.
- Readable labels.
- Subtle grid lines.
- Tooltip design.

### Chart 2 — HTTP status distribution

Create a compact donut chart or bar chart displaying:

- 2xx successful responses.
- 3xx redirects.
- 4xx client errors.
- 5xx server errors.

Include a readable legend.

### Chart 3 — Top endpoints

Create a horizontal bar chart of frequently requested endpoints.

Example paths:

- /api/products
- /api/orders
- /api/users
- /api/search

### Endpoint statistics table

Columns:

- Endpoint.
- Total requests.
- 4xx errors.
- 5xx errors.
- Error rate.

### Parsed logs table

Columns:

- Timestamp.
- HTTP method.
- Request path.
- Status code.
- Response bytes.
- Response duration, only when available.

Use compact table styling and semantic status indicators.

### Actions

- Download cleaned CSV.
- Explore anomalies.

### Empty state

When no dataset is loaded:

No dataset loaded.

Upload a supported access log or try the demo dataset.

Provide a return-to-home action.

## 13. Page 3 — Anomalies

Purpose: identify unusual server behavior and investigate the related requests.

Page title: Anomaly detection.

Subtitle: Identify unusual patterns in historical server activity.

### Model controls

Provide:

- Algorithm selector: Isolation Forest or K-Means.
- Five-minute time-window information.
- Run detection button.

Avoid exposing excessive ML hyperparameters.

### KPI cards

Create three cards:

- Analyzed windows: 288.
- Flagged windows: 8.
- Percentage flagged: 2.78%.

These are illustrative values.

### Anomaly timeline

Create a large time-series chart inspired by professional observability tools.

Display:

- Actual request activity.
- Typical historical baseline as a dashed line.
- Red or pink anomaly markers.
- Time axis.
- Request count axis.
- Legend.
- Tooltip with timestamp, observed value, typical value and anomaly score.

Use the appropriate colors for both themes.

The baseline is a historical statistical reference, not a model forecast.

### Detected anomalies table

Columns:

- Timestamp.
- Observed value.
- Typical value.
- Anomaly score.
- Descriptive unusual behavior.

Use clear selection states.

Do not label anomalies as confirmed attacks, incidents or server failures.

### Investigation section

When a time window is selected, show:

- Selected timestamp.
- Observed request count.
- Typical request count.
- Client error rate.
- Server error rate.
- Relevant endpoints.
- Descriptive statistical observation.

Example:

Request volume is considerably higher than the typical value. Review the most frequently requested endpoints and HTTP response codes during this window.

Include the note:

Statistical observation, not a confirmed root cause.

### Related requests table

Show actual requests from the selected anomalous time window.

Columns:

- Timestamp.
- Method.
- Path.
- Status.
- Bytes.

### Behavior clusters

Create a two-dimensional PCA scatter plot showing K-Means behavior clusters.

Use distinct theme-compatible colors and separate anomaly markers.

Include:

- Principal component 1.
- Principal component 2.
- Cluster legend.
- Explained variance information.

### Methodology

Add a small expandable section explaining:

- Isolation Forest.
- K-Means.
- PCA.
- Anomaly detection limitations.

Do not create a separate educational page.

### Export

Provide a Download anomaly report button.

### Empty and error states

Design states for:

- No dataset loaded.
- Insufficient data for machine learning.
- Detection not yet executed.
- Processing.
- Successful detection.
- No flagged windows.
- Model execution error.

## Page 4 — About

Use a text-focused page with a project introduction, three workflow steps, two columns for the methods and limitations, and a compact author profile. Separate each section with a thin rule. Stack the columns on narrow screens.

About is available without a dataset. It uses the shared header and footer, with the footer following the About content width.

## 14. Component library

Create reusable components and variants for:

- Header and navigation items.
- Primary, secondary and text buttons.
- Icon buttons.
- File upload.
- Metric cards.
- Select inputs.
- Date filters.
- Search inputs.
- Data tables.
- Status indicators.
- Alerts.
- Chart containers.
- Empty states.
- Terminal preview.
- Expandable sections.

Use consistent padding, typography, borders and colors.

Use focus, selected, disabled and error states where appropriate.

## 15. Iconography

Use Lucide-style outline icons.

Use one consistent icon family.

Preferred icon concepts:

- Scan search.
- Home.
- Bar chart.
- Activity.
- Upload cloud.
- File text.
- Download.
- Calendar.
- Filter.
- Search.
- Terminal.
- Database.
- Sun.
- Moon.
- GitHub.
- Information.
- Check circle.
- Warning triangle.
- Error circle.
- Chevron down.

Use 16–20 px icons for controls and 24–32 px icons for major upload or empty-state components.

Do not use decorative emoji.

## 16. Data visualization

Create reusable chart styles for:

- Time-series line chart.
- HTTP status distribution.
- Horizontal endpoint bar chart.
- Anomaly timeline.
- PCA scatter plot.

Use thin chart lines, restrained grid lines, clear legends and readable axis labels.

All sample data must be treated as illustrative placeholder data.

Do not invent model accuracy, verified incidents or performance improvements.

## 17. Technical implementation constraints

The website will be implemented using:

- Python.
- Streamlit.
- Pandas.
- NumPy.
- Scikit-learn.
- Plotly.

Design for native Streamlit components wherever possible.

Use simple stacked sections, columns, bordered containers, native widgets, charts and tables.

Avoid complex floating elements, custom overlays, elaborate menus, animated interactions and frontend features requiring React or a separate JavaScript framework.

The final design must be achievable by a solo student within 2–3 days.

Functionality and maintainability take priority over pixel-perfect decorative styling.

## 18. Expected Figma deliverables

Create:

- One logo concept with four export variations.
- One favicon.
- Two theme variable collections or modes.
- Typography styles.
- Spacing and border tokens.
- Reusable component library.
- Three desktop screens in Rosé Pine Dawn.
- Three desktop screens in Ristretto.
- Responsive tablet and mobile layouts.
- Upload, empty, processing, success and error states.
- Simple clickable navigation between the four pages.

Organize the Figma project into:

00 — Brand and Foundations

01 — Components

02 — Desktop / Light

03 — Desktop / Dark

04 — Responsive

05 — Application States

Do not add additional product features.

The finished design should look like an original, warm, minimalistic developer utility inspired by Omarchy, with clear information hierarchy and practical Streamlit implementation feasibility.

this is just an example overview you can design it in your own ways, your own guidelines in order to look this project professional, minimilistic and simple.
