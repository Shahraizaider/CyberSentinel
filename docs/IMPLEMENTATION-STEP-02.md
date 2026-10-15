# Step 2 React CSV scans

10 October 2026

The first React screen showed the saved model overview, but uploading a CSV
still opened the original dashboard. This step moves the CSV workflow into
React at `/react/#scan`, using the existing Flask scanner and saved model.

## What changed and why

| Before | After | Reason |
|---|---|---|
| The React CSV link opened the full dashboard. | A React upload form runs a scan and displays its results in the same workspace. | A second useful workflow puts the instructor's frontend suggestion into practice. |
| Saved scans were available only in the original interface. | Recent scans can be reopened, searched, filtered and paged through in React. | A user can return to an earlier result without uploading the file again. |
| React only made read requests for the overview. | The shared API client obtains the current session token before uploading a CSV. | Uploads retain the existing login and POST protections. |

The interface shows the saved run, classifier, alert policy and imputed cells.
It labels the prediction value as **model probability** and states that uploaded
traffic has no measured accuracy. CSV and PDF downloads include the whole saved
scan, even when the visible results have been filtered.

Scanning already existed before this step. The scan endpoints, prediction logic
and saved models are preserved. The added `/api/session` route returns the current
POST token through the existing access boundary with a no-store response.

## How this follows the instructor's feedback

| Earlier approach | Instructor's suggestion | Current position |
|---|---|---|
| Plain HTML, CSS and JavaScript frontend | Explore React or Next.js | React with Vite now provides the overview and CSV workflow. Other screens remain in the original dashboard. |
| Manually chosen model settings | Research GridSearchCV | Included in the refined plan; implementation and tuning are still pending. |
| Initial proposal and idea discussion | Refine the proposal and make a basic map | The [refined proposal](PROPOSAL-REFINED.md) and [project map](PROJECT-MAP.md) are on GitHub. |

We chose React for the frontend work. This step does not also introduce Next.js.
It does not retrain a model or claim a detection improvement.

## Code to review

- [`frontend/src/ScanPage.jsx`](../frontend/src/ScanPage.jsx): upload, history and results components.
- [`frontend/src/api.js`](../frontend/src/api.js): file checks, session bootstrap, multipart upload and result queries.
- [`frontend/src/main.jsx`](../frontend/src/main.jsx): navigation between React overview and scanning.
- [`frontend/src/styles.css`](../frontend/src/styles.css): desktop and phone layouts, with scrolling contained inside the results table.
- [`app.py`](../app.py): the protected session bootstrap route.
- [`frontend/tests/api.test.js`](../frontend/tests/api.test.js) and [`tests/test_react.py`](../tests/test_react.py): request behavior and access-boundary checks.

## Verification

The production build, 11 frontend tests and all 29 Python tests passed. The
frontend tests cover multipart upload, file limits, missing or expired sessions,
server errors and result query encoding. Python tests check that remote users
must sign in, responses are not cached and an incorrect POST token is rejected.

Edge browser checks passed at 1440px and 390px. A CSV upload returned 201 and
its 36 records appeared under the current run, `20260929-171353`. Paging, search,
no matches, alert filtering, CSV/PDF downloads and reopening a saved scan worked.
An invalid schema displayed the server error. An expired session displayed a
sign-in link without sending an upload. Saved results could still be opened when
the model-availability response was simulated as unavailable.

The browser example repeats the 12 recorded example rows three times to exercise
the second result page. It is a workflow test, not new traffic or an accuracy
experiment. The saved model's SHA256 was unchanged:
`d7002e99a03dee544df13b4e4f22e65a45952ff4a45fa0e6fafa6a90a1d09487`.
There were no browser page errors or page-wide horizontal overflow.

Docker and a hosted Render deployment have not been verified. These checks ran
against the local Flask service. Per-record SHAP is still in the full dashboard.

## Try it

Build the frontend as described in [Step 1](IMPLEMENTATION-STEP-01.md), start the
Python service and open `http://127.0.0.1:8765/react/#scan`. Download the feature
template or recorded example, choose a CSV and select **Run scan**. The file must
contain the required features and stay within 10 MB and 10,000 records. Labels
are optional and ignored; scanning does not train a model.

## Screenshots

These screenshots were taken from the running app on 10 October 2026. Unselected
scan history items are masked to keep unrelated filenames private. The existing
screen was captured in the same build for comparison.

### Existing CSV screen

![Existing CSV workflow](evidence/step-02-existing-scan.png)

### React CSV workflow on desktop

![React CSV upload and results](evidence/step-02-react-scan-desktop.png)

### React CSV workflow at phone width

![React CSV workflow at 390px](evidence/step-02-react-scan-phone.png)

## Next small step

Start GridSearchCV as a separate model experiment with a small declared search
space and a training-only cross-validation design. The already inspected test
results must not be used to select parameters or presented as a fresh holdout.

Update, 15 October 2026: the first RF-only search is recorded in [Step 3](IMPLEMENTATION-STEP-03.md). XGBoost search and held-out comparison remain pending.
