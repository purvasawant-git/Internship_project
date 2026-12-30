# Autoriders Internship Project

## Super Admin Credentials (Local / Seeded)

- **Username / Email:** `admin@autoriders.in`
- **Password:** `Admin@2026`

*(Seeded in [0003_seed_rbac_and_super_admin.py](backend/apps/accounts/migrations/0003_seed_rbac_and_super_admin.py).)*

---

## Running Locally (PowerShell)

Run each service in a separate terminal from the project root (`Internship_project`):

### 1. Django Backend Server (`http://127.0.0.1:8000`)
```powershell
backend\.venv\Scripts\python.exe backend\manage.py runserver 127.0.0.1:8000
```

### 2. Admin Web (`http://localhost:5173`)
*(Requires `VITE_API_URL` and `VITE_MAPTILER_KEY` in `admin-web/.env`.)*
```powershell
cd admin-web
npm run dev
```

### 3. Cloudflare Tunnel (`https://test.autoriders.download` -> `http://127.0.0.1:8000`)
```powershell
& "${env:ProgramFiles(x86)}\cloudflared\cloudflared.exe" tunnel run --token <YOUR_CLOUDFLARE_TUNNEL_TOKEN>
```

### 4. Build Driver App Release APK
```powershell
.\driver-app\scripts\build_release.ps1 -ApiBaseUrl "https://test.autoriders.download"
```
Output APK: `driver-app\build\app\outputs\flutter-apk\app-release.apk`
