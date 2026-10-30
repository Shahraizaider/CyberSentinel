# Step 9: Prepare the app for Vercel

The project needed hosting that could be used without the Render card step.
The existing Vercel Hobby account provides a possible route for both the React
interface and Flask model inference. This step prepares that route; it does not
claim a completed cloud deployment.

## What changed

- Added a Vercel entry point that loads the saved model and keeps every request
  behind the existing password gateway. It uses exact configured hostnames.
- Added Python dependency and build configuration. React assets are copied to
  Vercel's public directory while the app keeps its existing routes.
- Added private Blob storage for new cloud scans and review marks. A scan can
  be reopened from another worker without relying on the first worker's disk.
  The local app continues using its existing local files and SQLite database.
- Made the hosted POST token consistent between workers using the signing key.
- Added a 4 MB cloud upload limit and exposed the limit to the interfaces.
  The local limit remains 10 MB; the 10,000-row limit is unchanged.

## Why these changes matter

Copying a disk-backed Flask app into a serverless runtime can make a successful
upload disappear on the very next request if another worker serves it. A random
token generated separately in each worker can also reject a valid upload.
Shared private storage and a consistent token address those two failures.

No model was retrained or replaced. This is deployment work, not a new
detection result. Real laptop captures remain on the laptop.

## Verification and remaining work

All 78 Python tests and 20 React API tests passed, and the React production
build passed. The actual Vercel entry point also passed a local check with
temporary test credentials: remote login, exact-host rejection, model loading,
upload, reopening, SHAP, CSV/PDF routes and logout. The official Blob SDK imports
successfully. Storage was simulated; no live Vercel store was used in these tests.

Eight focused cloud tests exercise scan reopening through a different storage
client, stored-input SHAP, exports, private access flags, missing items, invalid
paths, storage failures, independent review changes and upload limits. The
operational model SHA256 remains
`d7002e99a03dee544df13b4e4f22e65a45952ff4a45fa0e6fafa6a90a1d09487`.

See [deployment status and limits](../DEPLOYMENT.md) for the remaining provider
steps. A successful Vercel Linux build, connected private store, HTTPS login and
real cloud scan round trip must be recorded before calling hosting complete.
Storage quotas, per-worker login throttling and unlisted objects after an
interrupted history write remain operational limitations.
