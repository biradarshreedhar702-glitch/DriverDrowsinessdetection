# Public Deployment (Laptop + Phone)

This guide deploys your Flask app to Render with HTTPS so it opens on any device.
It uses SQLite by default, so no external database setup is required.

## 1. Push project to GitHub

```powershell
git init
git add .
git commit -m "prepare for deployment"
git branch -M main
git remote add origin <YOUR_GITHUB_REPO_URL>
git push -u origin main
```

## 2. Deploy on Render

1. Open https://render.com and sign in.
2. Click `New +` -> `Web Service`.
3. Connect your GitHub repo.
4. Configure:
   - Runtime: `Python`
   - Build Command: `pip install -r requirements.txt`
   - Start Command: `gunicorn app:app`
5. Add environment variables:
   - `SECRET_KEY` = any long random string
   - `DB_ENGINE` = `sqlite`
   - `SQLITE_PATH` = `app.db`
   - `OPEN_BROWSER_ON_START` = `0`
6. Click `Create Web Service`.

## 3. Your public link

After deploy succeeds, Render gives a link like:

`https://your-service-name.onrender.com`

Open it on laptop or phone. The login page should open first.

## Optional: Use MySQL later

If you want persistent multi-instance DB later, set:

- `DB_ENGINE=mysql`
- `MYSQL_HOST`
- `MYSQL_PORT`
- `MYSQL_USER`
- `MYSQL_PASSWORD`
- `MYSQL_DATABASE`
