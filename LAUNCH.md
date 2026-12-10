# Going live

Steps to do once before the next release. Nothing here is needed for local development.

## 1. Replace what was exposed

Earlier commits of this public repository contain `db.sqlite3` (account names, emails, password
hashes, sessions and contact messages) and an old Django `SECRET_KEY`. Treat both as known to others.

1. Change the password of every account in that database, starting with the administrator:
   `python manage.py changepassword <username>`. Change it anywhere else it was used too.
2. Set a new `SECRET_KEY` in Vercel. This also ends every open session.
3. Remove the file from the Git history. This rewrites history, so make a backup copy of the
   repository folder first, and expect to clone again on other computers:

   ```bash
   pip install git-filter-repo
   git filter-repo --invert-paths --path db.sqlite3
   git remote add origin https://github.com/Reem-Almezeal/Planteer.git
   git push --force origin main
   ```

   Keep your own copy of `db.sqlite3` outside the folder before you start. Old commits can stay reachable on GitHub
   through forks and caches; GitHub Support can clear the caches.
4. Delete the old deployments in Vercel. Each one still has its own address and the old database.

## 2. Set up Vercel

In the project's settings, under Environment Variables:

| Variable | Needed for |
| --- | --- |
| `SECRET_KEY` | Everything. Add it to Preview as well as Production, or preview builds fail. |
| `DATABASE_URL` | Accounts, comments, contact messages and the admin. Any PostgreSQL works. |
| `AWS_*` | Uploading plant pictures. See `.env.example`. |
| `EMAIL_*` | Password reset by email. |

Give Preview its own database: each build runs the migrations on the one it is given.

Then check that no Build Command or Output Directory is overridden in the project settings.
`vercel.json` already selects the Django preset and the build command.

## 3. Create the administrator

With the production `DATABASE_URL` in your terminal's environment:

```bash
python manage.py createsuperuser
```

## 4. Check the result

- `/contact/messages/` in a private window leads to the login page.
- `/plants/plants/` shows every picture.
- `/ar/` opens the site in Arabic.
- The contact form saves a message, and the administrator can read it.
