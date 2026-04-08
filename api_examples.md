# OmniGram Auth API – Request & Response Examples

Base URL (local):  `http://localhost:8000`
Base URL (prod):   `https://your-render-app.onrender.com`

---

## POST `/auth/verify_user`

The single endpoint used by the OmniGram Android app for both signup and login.

---

### ✅ Case 1 – New user (signup)

**Request**
```bash
curl -X POST http://localhost:8000/auth/verify_user \
  -H "Content-Type: application/json" \
  -d '{
    "email":        "om@omnigram.com",
    "password":     "SecurePass@123",
    "name":         "Om Deepak",
    "username":     "om_deepak",
    "profile_url":  "https://cdn.omnigram.com/avatars/om.jpg",
    "login_method": "email_password"
  }'
```

**Response `200 OK`**
```json
{
  "success": true,
  "status":  "user_created_complete",
  "uid":     "a3f1c2d4e5b6789012345678abcdef01",
  "message": "User created complete."
}
```

---

### ✅ Case 2 – Existing user (login)

**Request** (same email, correct password)
```bash
curl -X POST http://localhost:8000/auth/verify_user \
  -H "Content-Type: application/json" \
  -d '{
    "email":        "om@omnigram.com",
    "password":     "SecurePass@123",
    "name":         "Om Deepak",
    "username":     "om_deepak",
    "login_method": "email_password"
  }'
```

**Response `200 OK`**
```json
{
  "success": true,
  "status":  "user_already_completed",
  "uid":     "a3f1c2d4e5b6789012345678abcdef01",
  "message": "User already completed."
}
```

---

### ❌ Case 3 – Username already taken

**Request** (different email, same username)
```bash
curl -X POST http://localhost:8000/auth/verify_user \
  -H "Content-Type: application/json" \
  -d '{
    "email":        "other@example.com",
    "password":     "SomePass@456",
    "name":         "Other User",
    "username":     "om_deepak",
    "login_method": "email_password"
  }'
```

**Response `400 Bad Request`**
```json
{
  "success": false,
  "status":  "username_taken",
  "uid":     null,
  "message": "Username is already taken."
}
```

---

### ❌ Case 4 – Wrong password

**Request** (existing email, wrong password)
```bash
curl -X POST http://localhost:8000/auth/verify_user \
  -H "Content-Type: application/json" \
  -d '{
    "email":        "om@omnigram.com",
    "password":     "WrongPassword",
    "name":         "Om Deepak",
    "username":     "om_deepak",
    "login_method": "email_password"
  }'
```

**Response `400 Bad Request`**
```json
{
  "success": false,
  "status":  "wrong_password",
  "uid":     null,
  "message": "Incorrect password."
}
```

---

### ❌ Case 5 – Invalid input (bad email)

**Response `422 Unprocessable Entity`**
```json
{
  "success": false,
  "status":  "invalid_input",
  "uid":     null,
  "message": "body → email: Invalid email format."
}
```

---

### ❌ Case 6 – Invalid username (contains @)

**Response `422 Unprocessable Entity`**
```json
{
  "success": false,
  "status":  "invalid_input",
  "uid":     null,
  "message": "body → username: Username must not contain @."
}
```

---

### ❌ Case 7 – Rate limit exceeded

**Response `429 Too Many Requests`**
```json
{
  "error": "Rate limit exceeded: 10 per 1 minute"
}
```

---

## Android Volley – Java Example

```java
// OmniGram Android – Auth API call using Volley
private void verifyUser(String email, String password, String name,
                         String username, String profileUrl) {

    String url = "https://your-render-app.onrender.com/auth/verify_user";

    JSONObject body = new JSONObject();
    try {
        body.put("email",        email);
        body.put("password",     password);
        body.put("name",         name);
        body.put("username",     username);
        body.put("profile_url",  profileUrl);
        body.put("login_method", "email_password");
    } catch (JSONException e) {
        e.printStackTrace();
        return;
    }

    JsonObjectRequest req = new JsonObjectRequest(
        Request.Method.POST, url, body,
        response -> {
            try {
                boolean success = response.getBoolean("success");
                String  status  = response.getString("status");
                String  message = response.getString("message");
                String  uid     = response.optString("uid", null);

                if (success) {
                    if ("user_created_complete".equals(status)) {
                        // new user – save uid, go to home screen
                        saveUidToPrefs(uid);
                        navigateToHome();
                    } else if ("user_already_completed".equals(status)) {
                        // existing user – same flow
                        saveUidToPrefs(uid);
                        navigateToHome();
                    }
                } else {
                    if ("username_taken".equals(status)) {
                        showError("This username is already taken.");
                    } else if ("wrong_password".equals(status)) {
                        showError("Incorrect password.");
                    } else {
                        showError(message);
                    }
                }
            } catch (JSONException e) {
                showError("Unexpected server response.");
            }
        },
        error -> {
            if (error.networkResponse != null) {
                int code = error.networkResponse.statusCode;
                showError("Error " + code + ". Please try again.");
            } else {
                showError("No network connection.");
            }
        }
    );

    req.setRetryPolicy(new DefaultRetryPolicy(
        10_000,                        // 10 sec timeout
        DefaultRetryPolicy.DEFAULT_MAX_RETRIES,
        DefaultRetryPolicy.DEFAULT_BACKOFF_MULT
    ));

    Volley.newRequestQueue(this).add(req);
}
```

---

## Firebase Database Structure (after first user)

```
omnigram-db/
├── users/
│   └── a3f1c2d4e5b6789012345678abcdef01/
│       ├── user_data/
│       │   ├── uid:            "a3f1c2d4..."
│       │   ├── email:          "om@omnigram.com"
│       │   ├── username:       "om_deepak"        ← original casing
│       │   ├── name:           "Om Deepak"
│       │   ├── profile_url:    "https://..."
│       │   ├── created_at:     "2024-07-15T10:30:00+00:00"
│       │   ├── created_at_ms:  1721039400000
│       │   ├── login_method:   "email_password"
│       │   ├── account_status: "active"
│       │   ├── last_login:     "2024-07-15T10:30:00+00:00"
│       │   └── last_login_ms:  1721039400000
│       ├── auth/
│       │   └── password_hash:  "sha256$<salt>$<hash>"  ← NEVER exposed
│       ├── following/
│       │   └── _init: true
│       ├── contents/
│       │   └── _init: true
│       ├── watched/
│       │   └── _init: true
│       └── status/
│           └── _init: true
│
├── usernames/
│   └── om_deepak: "a3f1c2d4..."     ← lowercase key → uid
│
└── email_index/
    └── om_omnigram_com: "a3f1c2d4..."  ← sanitised email → uid
```

---

## Health Check

```bash
curl http://localhost:8000/health
# {"healthy": true, "timestamp": 1721039400.123}
```
