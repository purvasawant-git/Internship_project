# Portable Database Migration & Setup (`db_init`)

Run these steps on any new machine to recreate **MySQL + MongoDB + Redis** automatically:

1. **MySQL (`attendance` + 3 privilege users `svc_operations`, `svc_attendance`, `svc_payroll`)**:
   ```powershell
   mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS attendance CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
   cmd /c "mysql -u root -p attendance < db_init\01_mysql_attendance.sql"
   ```
2. **Redis + MongoDB (Docker)**:
   ```powershell
   cd db_init
   docker compose up -d
   ```
   *(If MongoDB is installed natively instead of Docker, run `mongosh < db_init\mongo_init.js`.)*
