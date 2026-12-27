# Recovering document search

1. Open https://cloud.qdrant.io directly and check the Industrial_Agent cluster.
   If it is suspended, reactivate it. If it has been permanently deleted, create
   a replacement cluster or restore a snapshot you saved previously.
2. Copy the database endpoint from the cluster overview (not the console URL).
   Create a database API key for a replacement cluster.
3. In the Hugging Face Space settings, update `QDRANT_URL` and the
   `QDRANT_API_KEY` secret. For local runs, update `backend/.env` instead.
   Never commit these credentials.
4. Deploy the updated backend and restart the Space. Startup creates missing
   collections. `/health` reports `ok` when both collections are accessible,
   or `degraded` when Qdrant is unavailable. Other services can start during
   a Qdrant outage, but document search still needs a working database.
5. If the cluster was replaced without restoring a snapshot, upload the original
   PDFs again through the app to rebuild embeddings and parent sections. Empty
   collections do not restore lost documents. A local PDF is available under
   `backend/data/uploads`; check that it is the document you need before uploading.

Qdrant's retention and reactivation policy:
https://qdrant.tech/documentation/cloud-pricing-payments/

Free clusters can suspend again after inactivity. Keep independent copies of
source PDFs and snapshots; consider a paid cluster if continuous availability
is required.
