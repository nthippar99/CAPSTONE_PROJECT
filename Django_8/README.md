# NetPulse Django: Hands-on 8

This is an independent Django implementation of the NetPulse device inventory.
It uses its own SQLite database and does not import the FastAPI/React project or
its database. The sample devices are records, not automatically discovered or
probed network equipment.

## Setup

From `Django_8/` on Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_devices
python manage.py runserver 127.0.0.1:8085
```

On Windows PowerShell, create and activate the environment with:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Then install the requirements and run the same Django commands above. Open
`http://127.0.0.1:8085/` for the overview, `/devices/` for inventory, and
`/admin/` for Django Admin. Use another port if 8085 is already occupied.

## Django Admin

Create your own administrator interactively from `Django_8/`:

```bash
python manage.py createsuperuser
```

Enter the username and password directly in your terminal; do not share or
commit them. Sign in at `/admin/` to add, change, search, filter, or delete
devices. The dashboard's **Add device** link opens the Admin device-creation
page and redirects unauthenticated users to the Admin login.

No superuser is created automatically. The application is configured for
local development: dashboard pages are public, `DEBUG` defaults to enabled,
and the local signing key is generated in the ignored `.django-secret-key`
file unless `DJANGO_SECRET_KEY` is set. Use proper production configuration,
secret management, HTTPS, and access controls before deploying.

## Demo inventory

Run the seed a second time to check idempotency:

```bash
python manage.py seed_devices
```

On an initially empty database, the first run creates 15 devices and the second
creates none. The overview then shows 15 total, 11 online, 4 offline, and 5
locations. The command uses `get_or_create` by device ID and never overwrites
existing records. Counts may differ when other devices already exist.

## Django MTV and ORM

The request flow is browser -> URL -> view -> model/ORM -> SQLite -> template
-> browser. The project configures Django and the `devices` app owns the
inventory model, views, templates, Admin, and management command.

Try the ORM in `python manage.py shell`:

```python
from devices.models import Device

Device.objects.all()
Device.objects.count()
Device.objects.filter(status="Online")
Device.objects.filter(device_type="Router")
Device.objects.filter(location="Chennai")
Device.objects.filter(device_name__icontains="Router")
print(Device.objects.filter(location="Chennai").query)
```

The ORM builds SQL queries from model fields and filters; SQLite executes them.
The inventory page combines search, type, and status filters in a GET request.

## Validation and evidence

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py showmigrations devices
python manage.py test
```

On 2026-12-07, all 8 tests passed and the migration and system checks were clean.
The first seed created 15 records; the second created 0 and skipped 15. Browser
checks covered dashboard counts, combined filters, Clear, Admin login redirect,
and the layout at 320px. Admin create, search, filter, change, and delete were
tested using an isolated test database. An active superuser is now present, and
the Admin list, search, and Add Device workflow were checked in a browser using
a temporary database copy. Password-based Admin login still needs a manual check.

Evidence: [dashboard](evidence/dashboard.png), [combined filters](evidence/filters.png),
[mobile overview](evidence/mobile.png), and [Admin devices](evidence/admin-devices.png).
Never include passwords, secrets, or the local database in screenshots or
submissions.