# portfolio — crbntyp.com

## The live homepage is not the file you would expect

`home/index.html` **is** the page served at `https://crbntyp.com/`.
Verified byte-identical to the live root (md5 match), 3 Sep. There is
also a copy at the root: `/var/www/crbntyp/index.html` and `admin.html`. Ship both.

`https://crbntyp.com/portfolio/` is a *different, older* page. Editing it does
nothing to the homepage.

**Two deploy destinations, and they are not the same tree:**

| Local | Remote |
|---|---|
| `home/` | `/var/www/crbntyp/home/` → served at `/` |
| `api/` | `/var/www/crbntyp/portfolio/api/` |

The homepage calls `/portfolio/api/{site,project,blog,work}.php` — the API
lives under `portfolio/`, the page it serves under `home/`. Get this
backwards and the site half-works.

**Because source path and served path differ, "the file on disk is correct"
says nothing about what is live.** Always `curl https://crbntyp.com/`.

## Deploy — manual only

No workflow. `_tools/deploy/deploy.sh portfolio` targets `/portfolio/`, which
is the API tree, **not** the homepage. Deploying the homepage means rsyncing
`home/` to its own path. Confirm which one you mean first.

## Branch and build

Branch `master`. `npm run build` is `vite build`, but the live homepage is a
hand-authored file Vite does not produce — `dist/index.html` differs from live
and is not what ships.

## Landmines

- The database is the source of truth for the work: `work_items`, with each case
  study as JSON in `modules`. Nothing outside it writes to it.
- `source_ref` is the name in a project's address (`#/project/tunage`). The older
  projects' numbers are in `old_ref`, and links with those still work.
  If you change a `source_ref`, move the old one there or its links break.
- Case study pictures live in `uploads/work/<project>/`, with a 900px copy in
  `small/`. They are not in git. Full-size originals are only in `_originals/`
  on the Work drive (gitignored). Never clear that folder.
- New projects come from a folder: `scripts/draft.mjs` sends it to
  `api/work-draft.php`, which can only make hidden ones. `/?draft` shows hidden
  projects as pages to whoever is signed in to the admin.
- This file is tracked. Never put credentials in it.
