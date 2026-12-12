# SmartEval – Automatic AI Evaluation System

Full-stack AI answer sheet evaluation platform with a **React + Vite** frontend (Firebase Auth & Firestore) and a **FastAPI** backend (OCR + semantic answer evaluation).

## Free Deployment Guide

### 1. Backend (Hugging Face Spaces — Recommended Free AI/ML Host)
1. Create a new **Space** on [Hugging Face Spaces](https://huggingface.co/spaces) using the **Docker** SDK (16 GB RAM free tier).
2. Upload/sync the contents of `backend/` (including `Dockerfile`, `requirements.txt`, and `smarteval/`) to the Space.
3. Wait for the Docker build to finish and copy your Space URL (e.g., `https://<username>-<space-name>.hf.space`).

*(Alternative: **Render** Free Web Service using Root Directory `backend` and Docker runtime — note Render's 512 MB RAM limit is tight for local PyTorch/SBERT models.)*

### 2. Frontend (Vercel / Netlify / Firebase Hosting)
1. Import the GitHub repository into **Vercel** (or **Netlify**).
2. Set the build command to `npm run build` and output directory to `dist` (`vercel.json` is included for SPA routing).
3. Add the following Environment Variables (see `.env.example`):
   - `VITE_FIREBASE_API_KEY`
   - `VITE_FIREBASE_AUTH_DOMAIN`
   - `VITE_FIREBASE_PROJECT_ID`
   - `VITE_FIREBASE_STORAGE_BUCKET`
   - `VITE_FIREBASE_MESSAGING_SENDER_ID`
   - `VITE_FIREBASE_APP_ID`
   - `VITE_ADMIN_EMAIL`
   - `VITE_API_BASE_URL` → set to your deployed backend URL (e.g. `https://<username>-<space-name>.hf.space`)
4. Deploy!
