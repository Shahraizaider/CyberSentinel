# Step 10: JSON scans and Gemini-assisted report review

CSV-only input made it awkward to reuse exported traffic records. SHAP showed a model's arithmetic, but readers still needed to interpret it. This change adds JSON input and opt-in explanations for saved records and text PDFs.

## What changed

| Before | Now |
| --- | --- |
| CSV flow uploads | CSV or JSON, using the same saved model and feature validation |
| Tree SHAP values | Optional Gemini explanation of a selected prediction and up to eight SHAP contributions |
| PDF export only | Text-PDF upload, local preview, then optional AI report review |
| No API-key setup | Password field on the local AI report review page; environment secrets for hosting |

The React sidebar includes **Scan CSV / JSON** and **AI report review**. English and Roman Urdu explanations are supported. PDFs are documents to summarize; traffic classification still requires the model's 68 numeric flow features. No retraining or model promotion occurs.

## JSON input

Use an array of flat objects, one object per flow, with every required feature name. Names ignore case and surrounding spaces. Use `null` for a missing measurement. Duplicate normalized names, nested values, booleans, non-finite numbers, invalid numeric strings, empty records and more than 10,000 rows are rejected. Labels are ignored.

`/api/scans/example?format=json` downloads the same 12 recorded benchmark rows as the CSV example, not new traffic. Accepted records use the existing private CSV storage internally, preserving history, SHAP and CSV/PDF exports. Reports identify the original input format; older scans default to CSV.

## Local setup and use

1. Open `/react/#assistant` on the laptop. Enter your own Gemini API key and save it. The default model is `gemini-3.5-flash-lite`; a different compatible model can be configured.
2. The key stays in `.private/gemini.json`, excluded from GitHub. Current Google auth keys (`AQ.`) and legacy keys are accepted. Status responses never return it. Saving a key does not verify API access or quota.
3. Select a PDF and choose **Preview text locally**. Review the extracted text, select the consent checkbox, then choose **Analyze with Gemini**. Only that text is sent; the original PDF is not uploaded to Gemini.
4. For a flow, open its saved record/SHAP view and choose **Explain with Gemini** after consent. Only the prediction, probability, model name and up to eight feature contributions are sent. File names, full scans, record IDs and model run IDs are excluded from that prompt.

The Gemini `generateContent` API receives one request with a JSON output schema and no tools, chat history or external URL access. The key travels in the `x-goog-api-key` header, not the URL. Findings cite source IDs and exact quotes. The server rejects nonexistent quotes or sources, blocked responses and truncated output. This validates citation provenance, not every generated conclusion. Results are labelled AI-generated and rendered as text. LLM output never replaces a prediction, SHAP value or recorded metric.

API usage runs under the user's Google AI Studio project. The selected model has a published free tier, but project eligibility and quota still apply; paid projects may incur usage charges. This change does not enable billing or purchase credits. Google may use free-tier inputs and responses for product improvement. Do not submit personal or confidential information on the free tier. Provider data-use and retention policies apply even though this application does not save AI conversations.

## Limits and errors

- CSV/JSON limits remain 10 MB locally, 4 MB on the prepared Vercel path, and 10,000 records.
- PDFs: 4 MB, 20 pages, 18,000 extracted characters, with bounded decoded streams. Malformed, encrypted and image-only documents are rejected. Mixed PDFs identify pages without text. OCR, images and diagrams are not analyzed.
- A SHA-256 check binds analysis to the previewed PDF. The feature does not save the document or AI response on the server.
- Existing login and POST-token checks protect routes. API-key configuration is denied remotely, even after login.
- Missing keys, quota/access failures, timeouts, refusals, incomplete output and invalid citations produce visible errors. No simulated fallback is shown to users.
- One AI request at a time and 10 requests per 10 minutes **per worker**, with a 75-second HTTP timeout. This is not an account-wide spending limit. Browser cancellation or a timeout does not guarantee cancellation of an already-sent API call or release of provider quota.
- PDF extraction limits reduce resource risk but are not a sandbox for arbitrary hostile files. Public production hosting still needs broader resource and abuse testing.

## Hosting

Set `GEMINI_API_KEY` as a server secret and optionally `CYBERSENTINEL_LLM_MODEL`. Environment values take priority. Hosted mode never reads the laptop's key file. Vercel deployment remains pending.

## Verification

Automated checks exercise CSV/JSON prediction equivalence, strict input validation, scan history/SHAP/exports, PDF extraction/limits, preview identity, consent, local-only key setup, authentication/CSRF, minimal outbound evidence, provider errors and response/citation validation.

Verification on 3 November 2026: **95 Python tests and 25 frontend tests passed**, and the Vite production build completed. CSV and JSON produced identical predictions for the same 12 example records. The saved classifier artifact is unchanged. Against the running local service, the 12-record public JSON example, matching SHAP explanation, one-page PDF export and local PDF text preview also passed.

Provider responses are simulated in automated tests. A key was then configured privately, and Google's read-only model endpoint confirmed access to `gemini-3.5-flash-lite` and support for generation. Actual generation did **not** succeed: requests timed out, and Google returned HTTP 503 `UNAVAILABLE` with a high-demand message. A bounded diagnostic request to `gemini-3.8-flash` also timed out; it was not saved as the selected model. No billing changes or automatic model fallback were introduced.

The HTTP timeout is now 75 seconds, overload errors identify the provider status, and tests verify that failures do not trigger retries or expose provider details. **At the time of this 3 November verification, successful live record and PDF explanations remained unverified.** No generated fallback is presented as a real result. Only public benchmark/example facts were used for these checks. Packaging checks reject configured API credentials in allowlisted source files.

### Follow-up — 29 November 2026

A previous successful live Gemini PDF response misread the public scan report's flattened table text, treating the final value `7` (the **Benign** column) as seven attack predictions. The report table shows 12 scanned records, 5 attack predictions, 0 requiring review and 7 benign. The PDF extractor now uses pypdf's layout mode to retain horizontal column positions, and the preview uses a monospaced block so the same table alignment is visible before consent. The regression test exercises the actual ReportLab scan-report generator and checks that both header and value columns stay aligned.

The updated PDF/response test group (9 tests), all 25 React tests and the production build passed. The full Python suite rerun did not complete in this environment. A post-fix live Gemini request also could not be made: this execution environment rejected local service sockets and outbound Gemini access. The extraction fix is verified; a corrected Gemini interpretation of this report remains unverified. Review generated explanations against the aligned source table.

Sources: [Gemini API](https://ai.google.dev/api/generate-content), [structured output](https://ai.google.dev/gemini-api/docs/structured-output), [model](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite), [pricing and free tier](https://ai.google.dev/gemini-api/docs/pricing), [data use](https://ai.google.dev/gemini-api/terms), [PDF extraction](https://pypdf.readthedocs.io/en/stable/user/extract-text.html).
