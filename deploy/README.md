# Content in the migrations

`landingpage/seed/` (in git) holds the clinic content and its photos. Migration 0030 loads it when `migrate` runs on a
**brand new database** (one that still has only the starter rows). A site already in use is never overwritten.
So on a new server, `git pull`, `migrate` and `createsuperuser` are enough.

After you change content in the admin and want new servers to start with it, refresh the seed and commit it:

    py manage.py export_content --seed     # rewrites landingpage/seed/ (data + copy of media/)
    git add landingpage/seed && git commit

The tests skip this (they keep the plain starter rows).

# Moving the site content to another server

`db.sqlite3` and `media/` are not in git, so a new server only gets the starter rows from the migrations.
To carry over everything edited in the admin (doctors, schedules, info strip, departments, packages, FAQ, reviews, contact...):

On this machine:

    py manage.py export_content            # writes deploy/landingpage_data.json
    # also copy the whole media/ folder (doctor, package, gallery and carousel photos)

On the new server (after deploying the code and installing requirements):

    py manage.py migrate
    py manage.py createsuperuser           # admin users are not exported
    py manage.py import_content path/to/landingpage_data.json
    # put the media/ folder in the project root (MEDIA_ROOT)

`import_content` replaces all landingpage content in the target database; run it on a new or disposable database.
Alternative: copy `db.sqlite3` and `media/` as they are (this also copies the admin user and its password).

Before going live, remove the local sample data first (gallery photos with SAMPLE alt text, the sample Google reviews and summary,
and the fake Google link) and check the contact details.
