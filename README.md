# BookNet

BookNet is a social reading platform. Readers discover books, write reviews, keep a personal reading list and run reading clubs with meetings and book polls. It is built with Django 6.1, PostgreSQL, Celery, Redis and a REST API, and it is deployed with Docker Compose on AWS EC2.

- **Live site:** http://16.170.63.55/
- **API documentation (Swagger):** http://16.170.63.55/api/docs/
- **Source code:** https://github.com/EarthSub/BookNet

## Features

- **Accounts:** registration, login, profile with avatar, password change, password reset by email (one-hour link), account deletion, three roles (Members, Moderators, Librarians) managed with Django groups and permissions.
- **Catalog:** books, authors and genres with search, filters, sorting, pagination and cover uploads.
- **Reviews:** public to read, login required to write. One review per user and book. The average rating of a book updates automatically.
- **Library:** a personal reading list with the statuses "Want to read", "Currently reading" and "Read".
- **Reading clubs:** public and private clubs, join requests with approval, meetings and book polls with one vote per member.
- **Notifications:** in-app notifications (bell in the navigation) plus emails, sent by background tasks.
- **Contact form:** messages are saved and the team is notified by a background task.
- **REST API:** token and session authentication, filtering, search, ordering, pagination, throttling and OpenAPI documentation.
- **Security:** CSP, login throttling, security headers, CSRF protection, permission checks on every write.

## Project structure

| App | Purpose |
| --- | --- |
| `core` | Home and About pages, shared mixins and validators, cache helpers, security middleware, the `seed` command |
| `accounts` | Custom user model, profile, registration, login, groups and permissions |
| `catalog` | Book, Author, Genre |
| `reviews` | Review and the rating calculation |
| `library` | Reading list |
| `clubs` | Club, Membership, Meeting, BookPoll, PollOption, Vote |
| `contact` | Contact form and stored messages |
| `notifications` | Notification, TaskLog, delivery channels and Celery tasks |
| `api` | Django REST Framework serializers, viewsets, permissions, filters |

Views are class-based. Business rules live in models, querysets and small service modules, not in templates.

## Roles and permissions

Anonymous visitors can browse the catalog, authors, genres, reviews and public clubs. Everything that changes data needs a login. Three groups are created automatically, each with its own permissions, and can be reviewed in the admin site under "Groups":

| Group | Who | What it can do |
| --- | --- | --- |
| Members | Every new account | Write reviews, keep a reading list, add books and authors, create clubs, meetings and polls, vote. Edit and delete only their own content |
| Moderators | Staff who keep the community in order | Everything a member can do, plus edit or delete any review, club, meeting or poll, and edit user profiles |
| Librarians | Staff who maintain the catalog | Everything a member can do, plus edit or delete any book or author, and manage genres |

## Run it locally

Requirements: Python 3.13 or newer. PostgreSQL and Redis are optional for development.

```bash
git clone https://github.com/EarthSub/BookNet.git
cd BookNet
python -m venv .venv
.venv\Scripts\activate          # Windows
source .venv/bin/activate       # Linux and macOS
python -m pip install -r requirements.txt
copy .env.example .env          # Windows (optional, the defaults work without it)
cp .env.example .env            # Linux and macOS (optional)
python manage.py migrate
python manage.py seed           # optional demo data
python manage.py runserver
```

Open http://127.0.0.1:8000/.


### Demo data (optional)

The demo data is not needed to run the project. It only fills an empty site so that every feature can be tried right away, which is useful for evaluation. `python manage.py seed` creates 16 books with covers, 16 authors, 9 genres, 33 reviews, reading lists, three clubs with meetings and polls, and these demo accounts:

| Username | Role |
| --- | --- |
| `admin` | superuser (admin site at `/admin/`) |
| `moderator` | staff, Moderators group |
| `librarian` | staff, Librarians group |
| `anna`, `boris`, `clara`, `dimitar` | regular members |

All demo accounts share one password. The password is read from the `SEED_PASSWORD` variable in `.env` (the sample `.env.example` sets it to `demo1234!`), or from the `--password` option. If neither is given, a random password is generated and printed at the end of the command. It is never stored in the code.

The command is safe to run more than once, and it does not change the password of accounts that already exist. `python manage.py seed --reset` removes only the data it created.

**Change the passwords or run `seed --reset` on any site that is not a demo.**


## Configuration (`.env`)

All settings come from environment variables. `.env.example` lists every variable for development (the defaults work as they are), `deploy/production.env.example` lists the ones used on the server. The real `.env` is never committed.

| Variable | Meaning |
| --- | --- |
| `DEBUG` | `True` for development, `False` in production |
| `SECRET_KEY` | Required when `DEBUG=False` |
| `ALLOWED_HOSTS` | Comma-separated host names or IP addresses |
| `CSRF_TRUSTED_ORIGINS` | Origins allowed to submit forms, for example `http://1.2.3.4` |
| `DATABASE_URL` | PostgreSQL URL. Empty means SQLite |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` | Used by the database container |
| `CLOUDINARY_URL` | Stores uploaded images (covers, avatars) in Cloudinary. Empty means local `media/` |
| `CELERY_BROKER_URL` | Redis URL for the task queue. Empty means tasks run synchronously |
| `REDIS_URL` | Redis URL for the cache. Empty means an in-memory cache |
| `SITE_URL` | Public address, used for links in emails |
| `TRUSTED_PROXY` | `True` behind nginx, so the real client address is used for throttling |
| `HTTPS_ENABLED` | Turns on HTTPS redirect, HSTS and secure cookies. Keep `False` without a certificate |
| `EMAIL_BACKEND` and `EMAIL_*` | Console backend by default, SMTP is supported |
| `CONTACT_RECIPIENT` | Where contact form messages are sent |
| `SEED_PASSWORD` | Password for the demo accounts created by `seed` (optional) |

## Background tasks (Celery)

Tasks live in `notifications/tasks.py`.

| Task | Trigger |
| --- | --- |
| `send_welcome_email` | After registration |
| `send_contact_email` | After a contact message is saved |
| `notify_poll_created` | After a club owner creates a poll |
| `send_meeting_reminders` | Every hour, for meetings in the next 24 hours |
| `send_weekly_digest` | Every Monday at 08:00, the top rated books |
| `purge_old_task_logs` | Every night, removes old logs |

Every task retries up to three times with exponential backoff, and its status, arguments, result or error are saved in the `TaskLog` model, which can be inspected in the admin site. Tasks are queued after the database transaction commits and are idempotent, so a retry never sends the same notification twice.


To run a worker locally (needs Redis):

```powershell
$env:CELERY_BROKER_URL="redis://localhost:6379/0"      # Windows PowerShell
celery -A booknet worker -B -l info --pool=solo
```

```bash
export CELERY_BROKER_URL=redis://localhost:6379/0      # Linux and macOS
celery -A booknet worker -B -l info
```

The `--pool=solo` option is needed on Windows only, because the default process pool is not supported there. Set the same `CELERY_BROKER_URL` for `runserver`, so that the web process queues the tasks for the worker.

## REST API

Interactive documentation: `/api/docs/`. The schema is available at `/api/schema/`.

| Endpoint | Access | Description |
| --- | --- | --- |
| `POST /api/auth/token/` | public | Exchange username and password for a token |
| `GET /api/books/` | public | List books. Filters: `genre`, `author`, `year_from`, `year_to`, `min_rating`; `search`, `ordering` |
| `GET /api/books/{id}/` | public | Book details |
| `GET /api/books/{id}/reviews/` | public | Reviews of a book |
| `GET, POST /api/reviews/` | read public, write needs login | List and create reviews |
| `GET, PUT, PATCH, DELETE /api/reviews/{id}/` | author or moderator | Manage a review |
| `GET /api/clubs/`, `GET /api/clubs/{id}/` | login | Clubs visible to the user |
| `GET, POST /api/my-reading-list/` | login | The user's own reading list |
| `GET, PUT, PATCH, DELETE /api/my-reading-list/{id}/` | login, owner only | Manage an entry |


## Tests

```bash
python manage.py test
```

The suite has about 470 tests. It covers models, forms, views and permissions, the API, Celery tasks (including retries and idempotency), notifications, security features and the seed command.


## Deployment (AWS EC2 and Docker Compose)

The production stack runs five containers: `db` (PostgreSQL 17), `redis`, `web` (gunicorn), `worker` (Celery worker with beat) and `nginx`. Uploaded images go to Cloudinary, static files are served with WhiteNoise.

1. Launch an Ubuntu EC2 instance and attach an Elastic IP. In the security group open ports 22 (SSH) and 80 (HTTP).
2. Install Docker and the Compose plugin, then add your user to the `docker` group.
3. Clone the repository:
   ```bash
   git clone https://github.com/EarthSub/BookNet.git booknet
   cd booknet
   ```
4. Create `.env` from `deploy/production.env.example` and fill in `SECRET_KEY`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, `SITE_URL`, `POSTGRES_PASSWORD` and `CLOUDINARY_URL`. Set `SEED_PASSWORD` too if you plan to create the demo data.
5. Start everything:
   ```bash
   docker compose up -d --build
   ```
   Migrations run automatically when the `web` container starts.
6. Create demo data (the accounts get the `SEED_PASSWORD` from `.env`) or an administrator:
   ```bash
   docker compose exec web python manage.py seed
   docker compose exec web python manage.py createsuperuser
   ```
7. Check the worker: `docker compose logs worker --tail 20` should list the `notifications.*` tasks and `ready`.

To deploy an update:

```bash
git pull
docker compose up -d --build
docker compose restart nginx
```

The nginx restart is only needed when the `web` container was re-created, so that nginx picks up its new address.

### About HTTPS and `check --deploy`

The demo runs on plain HTTP, because it is served from an IP address without a domain name or certificate. For this reason `python manage.py check --deploy` reports, on the deployed configuration (`DEBUG=False`), four HTTPS-only warnings (`security.W004`, `W008`, `W012`, `W016`: HSTS, SSL redirect, secure session and CSRF cookies). Enabling them would make the site unreachable over HTTP.

With a domain and a certificate, set `HTTPS_ENABLED=True` in `.env`. That turns on the HTTPS redirect, HSTS and secure cookies, and the warnings disappear.

## Technology

Django 6.1, Django REST Framework, drf-spectacular, django-filter, Celery, Redis, PostgreSQL, Bootstrap 5 (vendored), WhiteNoise, Gunicorn, nginx, Docker Compose, Cloudinary.
