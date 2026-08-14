# Requirements Document

## Introduction

This feature replaces and extends the existing `/dashboard` route in the Cobaye FastAPI application with a modern, three-view real-time monitoring dashboard. The dashboard visualises live API health, ML-derived anomaly detections, and latency predictions for both the REST and GraphQL APIs. It is served directly by FastAPI as HTML/JS pages (no external frontend framework), uses Chart.js via CDN for charts, and communicates with the backend through periodic polling of the existing metrics endpoints and WebSocket `/ws/metrics`.

## Glossary

- **Dashboard**: The web-based monitoring interface served at `/dashboard` by the FastAPI application.
- **General_Dashboard**: The overview page (`/dashboard`) that aggregates metrics from both APIs and surfaces ML-generated alerts.
- **REST_Dashboard**: The page (`/dashboard/rest`) showing metrics and ML predictions specific to the REST API endpoints (`/users`, `/products`, `/checkout`, `/health`, `/orders`).
- **GraphQL_Dashboard**: The page (`/dashboard/graphql`) showing metrics and ML predictions specific to the GraphQL API.
- **Alert**: A visual notification displayed when an ML model detects `is_anomaly=1`, a latency prediction exceeds the configured threshold, or the error rate crosses 5 %.
- **ML_Engine**: The set of pre-trained scikit-learn models loaded by the FastAPI application (`rest_iforest`, `rest_rf_latency`, `rest_logreg_success`, `gql_iforest`, `gql_rf_latency`, `gql_gbr_latency`).
- **Polling_Client**: The JavaScript code in the browser that periodically calls REST endpoints to refresh displayed data.
- **WebSocket_Client**: The JavaScript code in the browser that connects to `/ws/metrics` for real-time push updates.
- **KPI_Card**: A compact UI card displaying a single numeric metric with label and unit.
- **Latency_Chart**: A time-series line chart rendering response-time data over time.
- **Anomaly_Score**: The numeric output of an IsolationForest model, where negative scores (below 0) indicate higher anomaly likelihood.
- **Success_Probability**: The numeric probability (0–1) produced by `rest_logreg_success` for a REST request.
- **High_Latency_Threshold**: A configurable value (default 500 ms for REST, 300 ms for GraphQL) above which predicted latency triggers an alert.

---

## Requirements

### Requirement 1: Multi-View Navigation

**User Story:** As an operator, I want to navigate between three distinct dashboard views, so that I can quickly switch focus between an overall summary and per-protocol details.

#### Acceptance Criteria

1. THE Dashboard SHALL expose three navigable views: General Dashboard at `/dashboard`, REST Dashboard at `/dashboard/rest`, and GraphQL Dashboard at `/dashboard/graphql`.
2. THE Dashboard SHALL render a persistent navigation bar on every view containing links to all three views.
3. WHEN a user clicks a navigation link, THE Dashboard SHALL load the corresponding view without a full-page reload (client-side navigation or standard anchor links are both acceptable).
4. THE Dashboard SHALL visually indicate the currently active view in the navigation bar.

---

### Requirement 2: General Dashboard – Real-Time Overview

**User Story:** As an operator, I want a general overview page that shows combined API health, so that I can assess the overall platform status at a glance.

#### Acceptance Criteria

1. THE General_Dashboard SHALL display KPI_Cards for: total requests, total failures, overall success rate (%), overall error rate (%), average latency (ms), median latency (ms), P95 latency (ms), and P99 latency (ms).
2. THE General_Dashboard SHALL display a combined Latency_Chart plotting average response times over time for both REST and GraphQL requests.
3. WHEN the `/ws/metrics` WebSocket is available, THE WebSocket_Client SHALL connect to it and refresh displayed metrics upon receiving each message.
4. IF the WebSocket connection fails or is unavailable, THEN THE Polling_Client SHALL fall back to polling `/metrics/realtime` at an interval of 5 seconds.
5. THE General_Dashboard SHALL display a status distribution chart (bar or pie) showing counts per HTTP status code from the REST metrics.
6. THE General_Dashboard SHALL display an endpoint traffic chart showing the request count per REST endpoint.
7. THE General_Dashboard SHALL show a "last updated" timestamp that reflects the time of the most recent data refresh.

---

### Requirement 3: Real-Time ML Alerts on General Dashboard

**User Story:** As an operator, I want to see immediate alerts when the ML models detect anomalies or high latency, so that I can respond to issues quickly.

#### Acceptance Criteria

1. WHEN the ML_Engine returns `is_anomaly=1` for any REST or GraphQL request, THE General_Dashboard SHALL display a visible alert card identifying the affected API type, endpoint or operation, and timestamp.
2. WHEN the ML_Engine returns a `predicted_latency_ms` value exceeding the High_Latency_Threshold, THE General_Dashboard SHALL display a visible alert card identifying the API type, predicted latency value, and timestamp.
3. WHEN the error rate metric exceeds 5 %, THE General_Dashboard SHALL display a visible alert card showing the current error rate value.
4. THE General_Dashboard SHALL maintain an alert list of the last 20 alerts, ordered from most recent to oldest.
5. WHEN no alerts are present, THE General_Dashboard SHALL display a "No active alerts" message in the alert panel.
6. WHEN a new alert arrives, THE General_Dashboard SHALL render it at the top of the alert list without requiring a page reload.

---

### Requirement 4: REST API Dashboard

**User Story:** As an API developer, I want a dedicated view for REST API metrics with ML predictions, so that I can investigate endpoint-specific performance and anomaly patterns.

#### Acceptance Criteria

1. THE REST_Dashboard SHALL display KPI_Cards for: total REST requests, error rate (%), average latency (ms), P95 latency (ms), and success rate (%).
2. THE REST_Dashboard SHALL display a Latency_Chart showing response times over time for the REST endpoints (`/users`, `/products`, `/checkout`, `/health`, `/orders`).
3. THE REST_Dashboard SHALL display a per-endpoint breakdown table showing request count, average latency, error rate, and success rate for each REST endpoint.
4. THE REST_Dashboard SHALL display the most recent ML predictions from the `rest_iforest` (anomaly detection), `rest_rf_latency` (latency prediction), and `rest_logreg_success` (success probability) models.
5. WHEN `rest_iforest` returns `is_anomaly=1`, THE REST_Dashboard SHALL highlight the affected row in the predictions table with a red visual indicator.
6. WHEN `rest_logreg_success` returns a `success_probability` below 0.5, THE REST_Dashboard SHALL display a warning indicator on the corresponding prediction entry.
7. THE REST_Dashboard SHALL refresh its data by polling `/metrics/realtime` every 5 seconds.
8. THE REST_Dashboard SHALL display the last 50 REST requests in a table with columns: timestamp, endpoint, HTTP method, status code, and response time.

---

### Requirement 5: GraphQL API Dashboard

**User Story:** As an API developer, I want a dedicated view for GraphQL API metrics with ML predictions, so that I can investigate operation-specific latency patterns and anomaly scores.

#### Acceptance Criteria

1. THE GraphQL_Dashboard SHALL display KPI_Cards for: total GraphQL requests, average latency (ms), P95 latency (ms), and average estimated query cost.
2. THE GraphQL_Dashboard SHALL display a Latency_Chart showing latency over time broken down by operation type (query, mutation, subscription).
3. THE GraphQL_Dashboard SHALL display an operation breakdown table showing request count and average latency per GraphQL operation type.
4. THE GraphQL_Dashboard SHALL display recent ML predictions from `gql_iforest` (anomaly score and `is_anomaly` flag) and `gql_rf_latency` or `gql_gbr_latency` (predicted latency) for the most recently received GraphQL metrics.
5. WHEN `gql_iforest` returns `is_anomaly=1`, THE GraphQL_Dashboard SHALL highlight the affected prediction entry with a red visual indicator.
6. THE GraphQL_Dashboard SHALL display an anomaly score trend chart plotting Anomaly_Score values over time for GraphQL requests.
7. THE GraphQL_Dashboard SHALL refresh its data by polling `/metrics/graphql` every 5 seconds.
8. THE GraphQL_Dashboard SHALL display the last 25 GraphQL requests in a table with columns: timestamp, operation type, latency (ms), and estimated query cost.

---

### Requirement 6: Chart Rendering with Chart.js

**User Story:** As an operator, I want all charts to be rendered with Chart.js, so that the dashboard has interactive, visually clear visualisations without additional dependencies.

#### Acceptance Criteria

1. THE Dashboard SHALL load Chart.js exclusively from a CDN URL with no local npm or build-tool dependency.
2. THE Dashboard SHALL render all time-series data as responsive line charts using Chart.js.
3. THE Dashboard SHALL render all distribution data (status codes, endpoint traffic) as bar or doughnut charts using Chart.js.
4. WHEN new data arrives from polling or WebSocket, THE Dashboard SHALL update existing chart datasets in-place rather than destroying and recreating chart instances.
5. THE Dashboard SHALL initialise each chart with a maximum of 60 data points; WHEN the limit is exceeded, THE Dashboard SHALL remove the oldest data point before appending the new one (sliding window).

---

### Requirement 7: Static File Serving and Route Registration

**User Story:** As a developer, I want all dashboard HTML files to be served by FastAPI, so that no additional web server is needed.

#### Acceptance Criteria

1. THE Dashboard SHALL be implemented as separate HTML files stored in a `cobaye_api/templates/` directory or served as inline `HTMLResponse` objects registered on their respective FastAPI routes.
2. THE Dashboard SHALL register routes `/dashboard`, `/dashboard/rest`, and `/dashboard/graphql` in the FastAPI application.
3. THE Dashboard route at `/dashboard` SHALL replace the existing `/dashboard` route in `cobaye_api/main.py`.
4. IF a user navigates to an unrecognised path under `/dashboard/*`, THEN THE Dashboard SHALL redirect the browser to `/dashboard`.

---

### Requirement 8: Responsive Layout and Accessibility

**User Story:** As an operator, I want the dashboard to be readable on desktop screens, so that I can monitor the platform from a standard workstation browser.

#### Acceptance Criteria

1. THE Dashboard SHALL use a CSS grid layout with responsive columns that reflow on viewports narrower than 768 px.
2. THE Dashboard SHALL use colour contrast ratios that meet WCAG 2.1 AA for all text elements (minimum 4.5:1 for normal text).
3. THE Dashboard SHALL provide descriptive `aria-label` attributes on all chart canvas elements.
4. THE Dashboard SHALL not depend on any external CSS framework (no Bootstrap, Tailwind CDN, etc.).

---

### Requirement 9: Error and Loading States

**User Story:** As an operator, I want the dashboard to communicate clearly when data is loading or when a backend call fails, so that I am not confused by stale or missing data.

#### Acceptance Criteria

1. WHEN a dashboard page first loads, THE Dashboard SHALL display a "Loading…" placeholder in each KPI_Card until the first successful data fetch completes.
2. IF a polling request to `/metrics/realtime` or `/metrics/graphql` returns a non-2xx HTTP status, THEN THE Dashboard SHALL display an inline error message in the affected section without disrupting the rest of the page.
3. IF the WebSocket connection drops, THEN THE Dashboard SHALL automatically attempt reconnection at 5-second intervals and display a "Reconnecting…" status badge.
4. THE Dashboard SHALL not throw unhandled JavaScript exceptions to the browser console during normal operation.
