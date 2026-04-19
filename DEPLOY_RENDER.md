# Public Deployment (Laptop + Phone)

This guide deploys your Flask app to Render with HTTPS so it opens on any device.

## 1. Push project to GitHub

```powershell
git init
git add .
git commit -m "prepare for deployment"
git branch -M main
git remote add origin <YOUR_GITHUB_REPO_URL>
git push -u origin main
```

## 2. Create cloud MySQL database

Use one of these:
- Railway MySQL
- PlanetScale
- Aiven MySQL

Collect these values:
- `MYSQL_HOST`
- `MYSQL_PORT`
- `MYSQL_USER`
- `MYSQL_PASSWORD`
- `MYSQL_DATABASE` (create `login_system` if missing)

Run this SQL once in that cloud database:

```sql
CREATE DATABASE IF NOT EXISTS login_system;
USE login_system;
CREATE TABLE IF NOT EXISTS users (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  email VARCHAR(255) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

## 3. Deploy on Render

1. Open https://render.com and sign in.
2. Click `New +` -> `Web Service`.
3. Connect your GitHub repo.
4. Configure:
   - Runtime: `Python`
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn app:app`
5. Add environment variables:
   - `SECRET_KEY` = any long random string
   - `MYSQL_HOST` = from your cloud DB
   - `MYSQL_PORT` = from your cloud DB
   - `MYSQL_USER` = from your cloud DB
   - `MYSQL_PASSWORD` = from your cloud DB
   - `MYSQL_DATABASE` = `login_system`
   - `OPEN_BROWSER_ON_START` = `0`
6. Click `Create Web Service`.

## 4. Your public link

After deploy succeeds, Render gives a link like:

`https://your-service-name.onrender.com`

Open it on laptop or phone. The login page should open first.
