# portfolio — crbntyp.com

## The live homepage is not the file you would expect

`behance-preview/index.html` **is** the page served at `https://crbntyp.com/`.
Verified byte-identical to the live root (md5 match), 3 Sep. It is not a
preview and not a draft, despite the folder name.

`https://crbntyp.com/portfolio/` is a *different, older* page. Editing it does
nothing to the homepage.

**Two deploy destinations, and they are not the same tree:**

| Local | Remote |
|---|---|
| `behance-preview/` | `/var/www/crbntyp/behance-preview/` → served at `/` |
| `api/` | `/var/www/crbntyp/portfolio/api/` |

The homepage calls `/portfolio/api/{site,project,blog,work}.php` — the API
lives under `portfolio/`, the page it serves under `behance-preview/`. Get this
backwards and the site half-works.

**Because source path and served path differ, "the file on disk is correct"
says nothing about what is live.** Always `curl https://crbntyp.com/`.

## Deploy — manual only

No workflow. `_tools/deploy/deploy.sh portfolio` targets `/portfolio/`, which
is the API tree, **not** the homepage. Deploying the homepage means rsyncing
`behance-preview/` to its own path. Confirm which one you mean first.

## Branch and build

Branch `master`. `npm run build` is `vite build`, but the live homepage is a
hand-authored file Vite does not produce — `dist/index.html` differs from live
and is not what ships.

## Landmines

- The database is the source of truth for the work: `work_items`, with each case
  study as JSON in `modules`. Behance was retired December 2026; nothing pulls
  from it. `behance-sync.php`, `behance-parse.php` and `behance_cache` are dead
  and only kept until Jonny says to delete them. Never re-enable the sync: it
  would write Behance's copy back over his edits.
- `source_ref` is the id in every project link. The older projects keep their
  Behance number there. Changing one breaks its links.
- Case study pictures live in `uploads/work/<project>/`, with a 900px copy in
  `small/`. They are not in git. Full-size originals are only in `_originals/`
  on the Work drive (gitignored). Never clear that folder.
- `api/behance.php` is an alias of `project.php` for cached copies of the page.
- This file is tracked. Never put credentials in it.
