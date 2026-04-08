# OmniGram Auth Backend

Production-ready Python + FastAPI backend for OmniGram's signup/login system.  
Uses Firebase Admin SDK (Realtime Database) for all data storage.

---

## Project structure

```
omnigram_auth/
├── main.py              ← FastAPI app, all routes
├── auth_service.py      ← Core business logic
├── firebase_config.py   ← Firebase Admin SDK init
├── models.py            ← Pydantic request/response schemas
├── utils.py             ← Helpers: hashing, UID, timestamps
├── requirements.txt
├── .env.example
├── firebase_rules.json  ← Paste into Firebase console
└── api_examples.md      ← Full curl + Android Volley examples
```

---

## Quick setup

### 1 – Clone and install
```bash
git clone <repo>
cd omnigram_auth
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 2 – Firebase service account
1. Go to [Firebase Console](https://console.firebase.google.com/)
2. Project Settings → Service Accounts → Generate new private key
3. Save as `serviceAccount.json` in the project root
4. **Never commit this file**

### 3 – Environment variables
```bash
cp .env.example .env
# Edit .env and fill in your values
```

### 4 – Run locally
```bash
uvicorn main:app --reload --port 8000
```
Swagger UI available at: http://localhost:8000/docs

---

## Deploy to Render

1. Push code to GitHub (make sure `.env` and `serviceAccount.json` are in `.gitignore`)
2. Create a new **Web Service** on Render
3. Set **Start Command**: `uvicorn main:app --host 0.0.0.0 --port $PORT`
4. Add environment variables in Render dashboard:
   - `FIREBASE_DATABASE_URL`
   - `FIREBASE_CREDENTIALS_JSON` ← paste the entire JSON as one line
5. Deploy

---

## Firebase Database Rules

Paste the contents of `firebase_rules.json` into  
**Firebase Console → Realtime Database → Rules**.

---

## Security notes

| Concern | How it's handled |
|---|---|
| Plain-text password storage | ❌ Never stored. PBKDF2-SHA256 with 32-byte random salt |
| Timing attacks on password compare | `secrets.compare_digest()` constant-time comparison |
| Username squatting | `usernames/` index checked before any write |
| Duplicate accounts | `email_index/` checked before creating new UID |
| UID stability | Generated once with `uuid4()`, never regenerated |
| Rate limiting | `slowapi` – 10 requests/minute per IP |
| Firebase credentials | Environment variable only, never in code |
| CORS | Configurable via `ALLOWED_ORIGINS` env var |
