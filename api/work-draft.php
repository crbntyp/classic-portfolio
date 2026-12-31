<?php
/*
 * A project from a folder: draft.json and its pictures, in one go. Run from the
 * shell, never from the web; scripts/draft.mjs is what calls it.
 *
 *   php work-draft.php <folder>
 *
 * It can only ever make a hidden project, or replace one that is still hidden.
 * Showing it is a button in the admin, and not something a script gets to press.
 */

if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit("This is a command, not an endpoint.\n");
}

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/work-schema.php';
require_once __DIR__ . '/work-case.php';

function stop(string $why): never
{
    fwrite(STDERR, "work-draft: {$why}\n");
    exit(1);
}

$dir = realpath($argv[1] ?? '') ?: stop('which folder?');
$draft = json_decode((string) @file_get_contents("{$dir}/draft.json"), true);
if (!is_array($draft)) {
    stop('draft.json is missing or is not valid JSON.');
}

$title = trim((string) ($draft['title'] ?? ''));
if ($title === '') {
    stop('it needs a title.');
}
ensureWorkTable($mysqli);
$kind = (string) ($draft['kind'] ?? '');
if (!in_array($kind, categorySlugs($mysqli), true)) {
    stop("kind has to be one of: " . implode(', ', categorySlugs($mysqli)) . '.');
}
$day = (string) ($draft['published'] ?? date('Y-m-d'));
if (DateTime::createFromFormat('!Y-m-d', $day)?->format('Y-m-d') !== $day) {
    stop('published has to be a date like 2026-12-30.');
}

$existing = null;
if (!empty($draft['ref'])) {
    $stmt = $mysqli->prepare('SELECT id, visible FROM work_items WHERE source_ref = ? AND source = "work"');
    $stmt->bind_param('s', $draft['ref']);
    $stmt->execute();
    $existing = $stmt->get_result()->fetch_assoc() ?: stop("there is no project called {$draft['ref']}.");
    if ($existing['visible']) {
        stop('that project is on the site. Change it in the admin, or hide it first.');
    }
}
$ref = $existing ? $draft['ref'] : workRef($mysqli, $title);

$stored = [];
$picture = static function (string $name, int $widest = WORK_LARGE) use ($dir, $ref, &$stored): array {
    $path = realpath("{$dir}/{$name}");
    if (!$path || !str_starts_with($path, $dir . '/')) {
        stop("no picture called {$name} in the folder.");
    }
    return $stored[$path] ??= storeWorkImage($path, $ref, $widest);
};

try {
    $blocks = [];
    foreach ($draft['blocks'] ?? [] as $block) {
        $caption = $block['caption'] ?? '';
        if (isset($block['text'])) {
            $blocks[] = ['type' => 'text', 'html' => $block['text']];
        } elseif (isset($block['image'])) {
            $blocks[] = ['type' => 'image', 'caption' => $caption] + $picture($block['image']);
        } elseif (isset($block['set'])) {
            $blocks[] = ['type' => 'collection', 'rows' => [array_map($picture, $block['set'])], 'repack' => true, 'phones' => $block['phones'] ?? false, 'caption' => $caption];
        } else {
            stop('a block has to have text, image or set.');
        }
    }
    $modules = json_encode(cleanModules($blocks), JSON_UNESCAPED_SLASHES | JSON_UNESCAPED_UNICODE | JSON_THROW_ON_ERROR);
    $cover = isset($draft['cover']) ? $picture($draft['cover'])['url'] : (reset($stored)['url'] ?? null);
    // The strip across the top of the project, when the cover is the wrong shape for it.
    $banner = isset($draft['banner']) ? $picture($draft['banner'], WORK_BANNER)['url'] : $cover;
} catch (InvalidArgumentException | RuntimeException $e) {
    stop($e->getMessage());
}

$joined = static fn(string $key, string $with): ?string => implode($with, array_map('trim', $draft[$key] ?? [])) ?: null;
$row = [
    'title' => $title,
    'kind' => $kind,
    'published_at' => $day,
    'tags' => $joined('tags', ', '),
    'tools' => $joined('tools', ', '),
    'intro' => trim((string) ($draft['intro'] ?? '')) ?: null,
    'features' => $joined('features', "\n"),
    'live_url' => trim((string) ($draft['live_url'] ?? '')) ?: null,
    'cover_url' => $cover ? workImage($cover, true) : null,
    'cover_large_url' => $banner,
    'modules' => $modules,
];

if ($existing) {
    $sets = implode(', ', array_map(static fn($c) => "{$c} = ?", array_keys($row)));
    // visible is asked again here: it could have been shown since it was looked up.
    $stmt = $mysqli->prepare("UPDATE work_items SET {$sets} WHERE id = ? AND visible = 0");
    $stmt->bind_param(str_repeat('s', count($row)) . 'i', ...[...array_values($row), $existing['id']]);
} else {
    $row += ['source' => 'work', 'source_ref' => $ref, 'visible' => 0,
        'sort_order' => (int) $mysqli->query('SELECT COALESCE(MIN(sort_order), 0) - 1 FROM work_items')->fetch_row()[0]];
    $stmt = $mysqli->prepare('INSERT INTO work_items (' . implode(', ', array_keys($row)) . ') VALUES (' . rtrim(str_repeat('?, ', count($row)), ', ') . ')');
    $stmt->bind_param(str_repeat('s', count($row)), ...array_values($row));
}
$stmt->execute();

echo json_encode(['ref' => $ref, 'title' => $title, 'replaced' => (bool) $existing, 'blocks' => count($blocks), 'pictures' => count($stored)]) . "\n";
