<?php
/*
 * One table for everything shown as work. It is the source of truth: titles,
 * dates, tags, covers and case studies are written here, in the admin, and
 * nothing outside this database overwrites them.
 *
 * Projects that had a number in their address before they had a name keep it as
 * old_ref, because that number is in every link anyone made to them.
 *
 *   source      "work" for everything on the site, "client" for the archive
 *   source_ref  the id in the address: #/project/<source_ref>
 *   old_ref     what the id used to be, where it was something else
 *   modules     the case study, as JSON: text, image, collection and video
 *               blocks in the order they appear
 *   payload     what the old site said about a client project, in full
 */

function ensureWorkTable(mysqli $db): void
{
    // CREATE TABLE IF NOT EXISTS does nothing to a table that already exists,
    // so a column added later has to be added explicitly.
    static $migrated = false;
    $db->query('CREATE TABLE IF NOT EXISTS work_items (
        id           INT AUTO_INCREMENT PRIMARY KEY,

        source       VARCHAR(16) NOT NULL,
        source_ref   VARCHAR(64) NOT NULL,
        old_ref      VARCHAR(64) NULL,

        title        VARCHAR(255) NOT NULL,
        subtitle     VARCHAR(500) NULL,
        url          VARCHAR(500) NULL,
        cover_url    VARCHAR(500) NULL,
        cover_large_url VARCHAR(500) NULL,
        accent       VARCHAR(9) NULL,
        published_at DATETIME NULL,
        payload      LONGTEXT NULL,

        tags         VARCHAR(500) NULL,
        tools        VARCHAR(500) NULL,
        modules      LONGTEXT NULL,

        banner_url   VARCHAR(500) NULL,
        intro        TEXT NULL,
        features     TEXT NULL,
        live_url     VARCHAR(255) NULL,
        kind         VARCHAR(32) NOT NULL DEFAULT "design",
        visible      TINYINT(1) NOT NULL DEFAULT 1,
        sort_order   INT NOT NULL DEFAULT 0,

        synced_at    INT NULL,
        created_at   TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

        UNIQUE KEY source_item (source, source_ref),
        KEY ordering (visible, sort_order)
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4');

    if (!$migrated) {
        $columns = [];
        $rows = $db->query('SHOW COLUMNS FROM work_items');
        while ($row = $rows->fetch_assoc()) {
            $columns[] = $row['Field'];
            // An enum of two sources meant a migration for a third.
            if ($row['Field'] === 'source' && str_starts_with($row['Type'], 'enum')) {
                $db->query('ALTER TABLE work_items MODIFY source VARCHAR(16) NOT NULL');
            }
        }
        if (!in_array('old_ref', $columns, true)) {
            $db->query('ALTER TABLE work_items ADD COLUMN old_ref VARCHAR(64) NULL AFTER source_ref');
        }
        if (!in_array('cover_large_url', $columns, true)) {
            $db->query('ALTER TABLE work_items ADD COLUMN cover_large_url VARCHAR(500) NULL AFTER cover_url');
        }
        if (!in_array('tags', $columns, true)) {
            $db->query('ALTER TABLE work_items ADD COLUMN tags VARCHAR(500) NULL AFTER payload');
        }
        if (!in_array('tools', $columns, true)) {
            $db->query('ALTER TABLE work_items ADD COLUMN tools VARCHAR(500) NULL AFTER tags');
        }
        if (!in_array('modules', $columns, true)) {
            $db->query('ALTER TABLE work_items ADD COLUMN modules LONGTEXT NULL AFTER tools');
        }
        if (!in_array('intro', $columns, true)) {
            $db->query('ALTER TABLE work_items ADD COLUMN intro TEXT NULL AFTER banner_url');
        }
        if (!in_array('features', $columns, true)) {
            $db->query('ALTER TABLE work_items ADD COLUMN features TEXT NULL AFTER intro');
        }
        $migrated = true;
    }
}

/**
 * Categories are rows, not an enum. An enum means a migration every time you
 * want a new one, and the point of the admin is that adding "motion" or
 * "print" should not need me.
 */
function ensureCategories(mysqli $db): void
{
    $db->query('CREATE TABLE IF NOT EXISTS work_categories (
        id         INT AUTO_INCREMENT PRIMARY KEY,
        slug       VARCHAR(32) NOT NULL UNIQUE,
        label      VARCHAR(64) NOT NULL,
        sort_order INT NOT NULL DEFAULT 0
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4');

    // Seeded once with what the work already uses, so nothing starts uncategorised.
    $existing = (int) $db->query('SELECT COUNT(*) FROM work_categories')->fetch_row()[0];
    if ($existing === 0) {
        $db->query('INSERT INTO work_categories (slug, label, sort_order) VALUES
            ("app", "App", 0), ("design", "Design", 1), ("client", "Client", 2)');
    }
}

/*
 * What to call a tag here, where that differs from how it is stored.
 */
function ensureTagLabels(mysqli $db): void
{
    $db->query('CREATE TABLE IF NOT EXISTS work_tag_labels (
        tag    VARCHAR(64) NOT NULL PRIMARY KEY,
        label  VARCHAR(64) NOT NULL,
        hidden TINYINT(1) NOT NULL DEFAULT 0
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4');
}

/** Raw tag => how to show it. Absent means show it as it came. */
function tagLabels(mysqli $db): array
{
    ensureTagLabels($db);
    $labels = [];
    $rows = $db->query('SELECT tag, label, hidden FROM work_tag_labels');
    while ($row = $rows->fetch_assoc()) {
        $labels[$row['tag']] = ['label' => $row['label'], 'hidden' => (bool) $row['hidden']];
    }
    return $labels;
}

/**
 * Tags are stored in whatever case they were typed — mostly lower.
 * Title casing them by hand would flatten the ones that carry their own
 * capitals, so a word that already has some is left exactly as it is, and the
 * acronyms are named rather than guessed at: "ux" is not "Ux".
 *
 * A label set in the admin overrides all of this, which is where the likes of
 * "SoundCloud" get their inner capital.
 */
function titleTag(string $tag): string
{
    static $acronyms = [
        'ui' => 'UI', 'ux' => 'UX', 'ai' => 'AI', 'api' => 'API', 'ux/ui' => 'UX/UI',
        'css' => 'CSS', 'html' => 'HTML', 'js' => 'JS', 'php' => 'PHP', 'sql' => 'SQL',
        'dj' => 'DJ', 'seo' => 'SEO', '3d' => '3D', '2d' => '2D', 'nft' => 'NFT',
        'cv' => 'CV', 'wow' => 'WoW', 'fpl' => 'FPL',
    ];

    $words = preg_split('/\s+/', trim($tag)) ?: [];
    $out = array_map(static function (string $word) use ($acronyms): string {
        $lower = mb_strtolower($word);
        if (isset($acronyms[$lower])) {
            return $acronyms[$lower];
        }
        /*
         * SHOUTING is not capitalisation. Tags are kept however they
         * were typed, and "ILLUSTRATION" next to "Design" reads as a mistake —
         * so an all-caps word longer than an acronym is title cased, while
         * anything with its own internal capitals is left alone (SoundCloud,
         * iOS, WoW).
         */
        if (mb_strtoupper($word) === $word && mb_strlen($word) > 3) {
            return mb_strtoupper(mb_substr($lower, 0, 1)) . mb_substr($lower, 1);
        }
        if ($word !== $lower) {
            return $word;
        }
        return mb_strtoupper(mb_substr($word, 0, 1)) . mb_substr($word, 1);
    }, $words);

    return implode(' ', $out);
}

/** Tags as stored: comma separated, trimmed, empties dropped. */
function splitTags(?string $tags): array
{
    if (!$tags) {
        return [];
    }
    return array_values(array_filter(array_map('trim', explode(',', $tags))));
}

/*
 * Features are written one to a line, which is the only format that is as easy
 * to type as it is to read back. Blank lines are how you space a list out while
 * writing it, so they are dropped rather than rendered as gaps.
 */
function splitLines(?string $text): array
{
    if (!$text) {
        return [];
    }
    return array_values(array_filter(array_map('trim', preg_split('/\r\n|\r|\n/', $text))));
}

/**
 * Whether to include hidden projects: only when asked, and only for someone
 * signed in to the admin. It is how a draft is seen as a page before it is one.
 */
function showingDrafts(): bool
{
    return isset($_GET['draft'], $_SESSION['portfolio_admin']);
}

/** The category slugs currently allowed, in the order the admin put them. */
function categorySlugs(mysqli $db): array
{
    $slugs = [];
    $rows = $db->query('SELECT slug FROM work_categories ORDER BY sort_order, id');
    while ($row = $rows->fetch_row()) {
        $slugs[] = $row[0];
    }
    return $slugs;
}

/**
 * Write an imported row, leaving everything the admin owns alone. The column list
 * in the UPDATE is deliberately short: anything not named here survives a second
 * import, which is how a banner or a hidden flag outlives one.
 */
function upsertSyncedItem(mysqli $db, array $item): void
{
    $stmt = $db->prepare(
        'INSERT INTO work_items
            (source, source_ref, title, subtitle, url, cover_url, accent, published_at, payload, kind, sort_order, synced_at)
         VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
         ON DUPLICATE KEY UPDATE
            title = VALUES(title),
            subtitle = VALUES(subtitle),
            url = VALUES(url),
            cover_url = VALUES(cover_url),
            accent = VALUES(accent),
            published_at = VALUES(published_at),
            payload = VALUES(payload),
            synced_at = VALUES(synced_at)'
    );

    $stmt->bind_param(
        'ssssssssssii',
        $item['source'],
        $item['source_ref'],
        $item['title'],
        $item['subtitle'],
        $item['url'],
        $item['cover_url'],
        $item['accent'],
        $item['published_at'],
        $item['payload'],
        $item['kind'],
        $item['sort_order'],
        $item['synced_at']
    );
    $stmt->execute();
}
