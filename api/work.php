<?php
/*
 * The work, as the site reads it: one list, ordered and filtered the way the
 * admin left it.
 *
 * Only visible rows come out. Ordering is the admin's sort_order first, then
 * newest published, then title — so an item nobody has ordered still lands
 * somewhere sensible rather than at random. The categories come too, because
 * the site groups the work by them and titles each group with their label.
 */

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/work-schema.php';

ensureWorkTable($mysqli);
ensureCategories($mysqli);

$rows = $mysqli->query(
    'SELECT source, source_ref, old_ref, title, subtitle, url, cover_url, cover_large_url, accent,
            published_at, banner_url, intro, features, live_url, kind, sort_order, tags
     FROM work_items
     WHERE visible = 1 OR ' . (showingDrafts() ? 'source = "work"' : '0') . '
     ORDER BY sort_order ASC, published_at DESC, title ASC'
);

$items = [];
// Client work: a picture and a line each, with no page of its own.
$clients = [];
while ($row = $rows->fetch_assoc()) {
    // One banner does both jobs, the card and the project page. Without one, a
    // project has a cover for each.
    $banner = $row['banner_url'] ?: null;

    if ($row['source'] === 'client') {
        $clients[] = ['name' => $row['title'], 'intro' => $row['intro'], 'cover' => $banner];
        continue;
    }

    $items[] = [
        'source' => $row['source'],
        // What the address and project.php both know it by.
        'id' => $row['source_ref'],
        // Its number from before, so an old link still finds it.
        'oldId' => $row['old_ref'],
        'name' => $row['title'],
        'subtitle' => $row['subtitle'],
        // About the work done. It leads a project page.
        'intro' => $row['intro'],
        // One per line as written, a list by the time it gets here. Empty for
        // everything that is not an app, which is why the panel can be absent.
        'features' => splitLines($row['features']),
        'url' => $row['url'],
        'cover' => $banner ?: $row['cover_url'],
        'coverLarge' => $banner ?: ($row['cover_large_url'] ?: $row['cover_url']),
        'hasOwnBanner' => (bool) $banner,
        'accent' => $row['accent'],
        'liveUrl' => $row['live_url'],
        'kind' => $row['kind'],
        // Epoch, which is what the front end formats.
        'published' => $row['published_at'] ? strtotime($row['published_at']) : null,
        // Title cased on the way out, so they can be typed any way.
        'tags' => array_map('titleTag', splitTags($row['tags'])),
    ];
}

/*
 * The categories travel with the work, in the order the admin put them: the
 * site groups by them and titles the groups with their labels, so adding
 * "Engineering" in the admin puts an Engineering section on the page without
 * anyone editing the front end.
 */
$categories = [];
$rows = $mysqli->query('SELECT slug, label FROM work_categories ORDER BY sort_order, id');
while ($row = $rows->fetch_assoc()) {
    $categories[] = $row;
}

jsonResponse(['categories' => $categories, 'items' => $items, 'clients' => $clients]);
