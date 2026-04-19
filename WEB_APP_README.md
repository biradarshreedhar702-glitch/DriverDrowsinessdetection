# Signup and Login Web App

This is a Flask frontend/backend web app connected to a MySQL database. It supports user signup, password hashing, login, logout, and a protected dashboard page.

## Project Files

- `app.py` - Flask backend and MySQL connection
- `templates/` - HTML pages for signup, login, and dashboard
- `static/styles.css` - frontend styling
- `schema.sql` - MySQL database and users table
- `.env.example` - environment variable template
- `requirements.txt` - required Python libraries

## Required Libraries

```txt
Flask
mysql-connector-python
python-dotenv
```

The existing project also includes OpenCV, MediaPipe, and NumPy for the drowsiness detector.

## 1. Install Dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## 2. Create MySQL Database

First create your `.env` file:

```powershell
Copy-Item .env.example .env
```

Edit `.env` with your MySQL password:

```env
MYSQL_PASSWORD=your_mysql_password
```

Then create the database with Python:

```powershell
python init_db.py
```

This is the recommended setup method on Windows because it does not require the `mysql` command-line program to be on PATH.

If the MySQL command-line program is installed and available, you can also run:

```powershell
Get-Content schema.sql | mysql -u root -p
```

You can also open MySQL Workbench and run the SQL from `schema.sql` manually:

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

## 3. Check Database Connection Settings

Your `.env` file should contain:

```env
SECRET_KEY=replace-with-a-long-random-secret
MYSQL_HOST=localhost
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your_mysql_password
MYSQL_DATABASE=login_system
```

## 4. Run the Web App

```powershell
python app.py
```

Open this URL in your browser:

```text
http://127.0.0.1:5000
```

## Routes

- `/signup` - create a new account
- `/login` - log in to an existing account
- `/dashboard` - protected page after login
- `/logout` - log out

## Security Notes

- Passwords are stored as secure hashes, not plain text.
- SQL queries use parameterized values to help prevent SQL injection.
- Change `SECRET_KEY` before using this outside local testing.
