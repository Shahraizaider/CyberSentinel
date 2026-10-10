# Step 1 React overview

3 October 2026

The instructor asked us to explore React or Next.js instead of building the whole frontend with page scripts. This step starts that work with one screen: the model overview. It uses the existing Flask API and the current saved model.

## What changed

| Before | After | Why we made this change |
|---|---|---|
| The dashboard updated the page through one JavaScript script. | A React overview now lives at `/react/`, with separate navigation, metric card and model comparison components. | The next screens can reuse these components instead of adding more direct DOM updates. |
| Frontend code was served as handwritten static files. | Vite builds the React source into local assets served by Flask. | This gives us a repeatable build and keeps the frontend and API on the same origin. |
| There was no React API client. | One client handles loading, expired sessions, service errors and a model changing during a request. | The overview should show one consistent saved run and explain when it cannot load data. |

This is a frontend change. It does not improve model accuracy. The scores shown on the React screen come from the existing `/api/summary` response; they are not new experimental results.

## What to look at in the code

- [`frontend/src/main.jsx`](../frontend/src/main.jsx): the overview and its components.
- [`frontend/src/api.js`](../frontend/src/api.js): the two API requests and error handling.
- [`frontend/vite.config.js`](../frontend/vite.config.js): the build output and development proxy.
- [`app.py`](../app.py): the route that serves the built React page using the existing login boundary.
- [`frontend/tests/api.test.js`](../frontend/tests/api.test.js) and [`tests/test_react.py`](../tests/test_react.py): API consistency and route checks.

## Try it locally

Install Node.js 24 and pnpm 11.25.0, then run these commands from `frontend`:

```sh
pnpm install --frozen-lockfile
pnpm test
pnpm build
```

Start the Python service with the usual launcher and open `http://127.0.0.1:8765/react/`. The old dashboard also has a **React overview** link. The CSV, comparison and dataset navigation links still open the existing dashboard screens.

For frontend development, run `pnpm dev`. Open the address printed by Vite, including the `/static/react/` base path. API requests are proxied to the local Flask service on port 8765. Use the built Flask page to check remote authentication and the production security policy.

## Verification

- The Vite production build passed.
- Six frontend API tests passed, covering an unloaded model, matching run IDs, a changed run, an expired session, an unexpected HTML response and a JSON service error.
- All 27 Python tests passed, including the three new React route checks. These verify the built page, the existing remote login boundary and the response when no build exists.
- Browser checks passed at 1440px and 390px. The displayed run ID and selected classifier's recall matched the API. Refresh, empty data, expired login, a service error and retry worked. There was no page-wide horizontal overflow or browser page error.

The Dockerfile now builds the frontend before copying its assets into the Python image. Source packaging includes the frontend files, with dependencies and build output kept out of Git. Docker is not installed on this laptop, so the image build and a hosted deployment have not been verified.

## Screenshots for review

These screenshots were taken from the running local application on 3 October 2026. The existing dashboard was recorded in the same build for comparison; it is not a reconstructed screenshot from an earlier date.

### Existing dashboard

![Existing dashboard](evidence/step-01-before.png)

### React overview on desktop

![React overview on desktop](evidence/step-01-react-desktop.png)

### React overview on a phone width

![React overview at 390px](evidence/step-01-react-phone.png)

## Next small step

Move the CSV upload and results screen into React, using the existing scan API. GridSearchCV remains a separate research step; this commit does not tune or replace the saved model.

Update, 10 October 2026: the CSV workflow is now implemented in [Step 2](IMPLEMENTATION-STEP-02.md). The verification above records the original Step 1 checks.

We chose a component-based React app with a Vite build after reading the [React setup guide](https://react.dev/learn/build-a-react-app-from-scratch) and [Vite documentation](https://vite.dev/guide/).
