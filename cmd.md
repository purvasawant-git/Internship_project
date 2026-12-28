To run **only the email automation**, open your terminal in the project directory (`c:\Autoriders_Group\Automations\Variance_Calculator`) and use the following commands:

---

### **1. Send All Enabled Routes (Standard Execution)**
```powershell
python -m app.services.email_service --all-routes
```
*(This reads `.env`, finds your enabled routes like `HEAD_OFFICE` and `HO`, bundles the latest Excel files & dashboards, and sends them via SMTP).*mg

---

### **2. Dry Run First (Recommended to verify attachments without actually emailing)**
```powershell
python -m app.services.email_service --all-routes --dry-run
```
*(Prints recipients, CCs, and attached files with sizes on your screen without contacting the SMTP server).*

---

### **3. Send for a Specific Date or Specific Route**
- **Specific Date:**
  ```powershell
  python -m app.services.email_service --all-routes --date 22-11-2026
  ```
- **Specific Route Only (e.g. `HEAD_OFFICE` or `HO`):**
  ```powershell
  python -m app.services.email_service --route HEAD_OFFICE
  ```
- **List All Configured Routes & Enabled Status:**
  ```powershell
  python -m app.services.email_service --list-routes
  ```