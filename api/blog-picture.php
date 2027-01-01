<?php
/*
 * The picture that goes with a post. Run from the shell, never from the web;
 * scripts/post-picture.mjs is what calls it.
 *
 *   php blog-picture.php                  posts with no picture, as JSON
 *   php blog-picture.php <slug>           that post, whether or not it has one
 *   php blog-picture.php <slug> <file>    give it this picture
 *
 * It only ever touches the picture: not the words, and not whether it is live.
 */

if (PHP_SAPI !== 'cli') {
    http_response_code(403);
    exit("This is a command, not an endpoint.\n");
}

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/work-case.php';

function stop(string $why): never
{
    fwrite(STDERR, "blog-picture: {$why}\n");
    exit(1);
}

if (!$mysqli->query("SHOW COLUMNS FROM shrug_entries LIKE 'image'")->num_rows) {
    $mysqli->query('ALTER TABLE shrug_entries ADD image VARCHAR(255) NULL AFTER tags');
}

[, $slug, $file] = $argv + [null, null, null];
$plain = static fn(string $html): string => trim(html_entity_decode(
    strip_tags(preg_replace('#</(p|h[1-6]|li|blockquote)>|<br\b[^>]*>#i', "\n", $html)), ENT_QUOTES | ENT_HTML5, 'UTF-8'
));

if ($file === null) {
    // Drafts count, so a picture is ready before the post is shown. Old drafts
    // that were never finished do not.
    $where = $slug === null
        ? "(image IS NULL OR image = '') AND (published = 1 OR created_at > NOW() - INTERVAL 30 DAY)"
        : 'slug = ?';
    $stmt = $mysqli->prepare("SELECT slug, title, content, published, image FROM shrug_entries WHERE {$where} ORDER BY created_at DESC");
    if ($slug !== null) {
        $stmt->bind_param('s', $slug);
    }
    $stmt->execute();
    $posts = [];
    foreach ($stmt->get_result() as $row) {
        $posts[] = ['slug' => $row['slug'], 'title' => $row['title'], 'text' => $plain($row['content']), 'published' => (bool) $row['published'], 'image' => $row['image']];
    }
    exit(json_encode($posts, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES | JSON_INVALID_UTF8_SUBSTITUTE) . "\n");
}

$stmt = $mysqli->prepare('SELECT id FROM shrug_entries WHERE slug = ?');
$stmt->bind_param('s', $slug);
$stmt->execute();
$id = $stmt->get_result()->fetch_row()[0] ?? stop("there is no post called {$slug}.");
try {
    $url = storeWorkImage($file, 'undo-stack')['url'];
} catch (InvalidArgumentException | RuntimeException $e) {
    stop($e->getMessage());
}
$stmt = $mysqli->prepare('UPDATE shrug_entries SET image = ? WHERE id = ?');
$stmt->bind_param('si', $url, $id);
$stmt->execute();
echo json_encode(['slug' => $slug, 'image' => $url], JSON_UNESCAPED_SLASHES) . "\n";
