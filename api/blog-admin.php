<?php
/*
 * Writing, from the other side. Everything here needs a session.
 *
 *   GET  blog-admin.php            every post, drafts included
 *   GET  blog-admin.php?id=<id>    one post, with its body
 *   POST blog-admin.php?do=save    create or update
 *   POST blog-admin.php?do=delete  remove one
 *
 * The table is shrug_entries, which is what it has always been called. The
 * section is called The Undo Stack on screen; renaming a live table with real
 * rows in it to match a label would be work with no upside.
 */

require_once __DIR__ . '/config.php';

requireAuth();

// makeSlug() lives in config.php: blog-publish.php needs the same rule.

if ($_SERVER['REQUEST_METHOD'] === 'GET') {
    $id = isset($_GET['id']) ? (int) $_GET['id'] : null;

    if ($id) {
        $stmt = $mysqli->prepare(
            'SELECT id, title, slug, content, tags, published, sort_order, created_at
             FROM shrug_entries WHERE id = ?'
        );
        $stmt->bind_param('i', $id);
        $stmt->execute();
        $row = $stmt->get_result()->fetch_assoc();
        if (!$row) {
            jsonResponse(['error' => 'No post with that id.'], 404);
        }
        $row['published'] = (bool) $row['published'];
        jsonResponse($row);
    }

    $rows = $mysqli->query(
        'SELECT id, title, slug, tags, published, sort_order, created_at,
                CHAR_LENGTH(content) AS chars
         FROM shrug_entries ORDER BY created_at DESC, id DESC'
    );
    $posts = [];
    while ($row = $rows->fetch_assoc()) {
        $row['published'] = (bool) $row['published'];
        $row['words'] = (int) round($row['chars'] / 5.6); // rough, and only for a read time
        $posts[] = $row;
    }
    jsonResponse($posts);
}

$action = $_GET['do'] ?? null;

if ($action === 'save') {
    $id = (int) ($_POST['id'] ?? 0) ?: null;
    $title = trim((string) ($_POST['title'] ?? ''));
    $content = (string) ($_POST['content'] ?? '');
    $tags = trim((string) ($_POST['tags'] ?? ''));
    $published = ($_POST['published'] ?? '0') === '1' ? 1 : 0;

    if ($title === '') {
        jsonResponse(['success' => false, 'message' => 'A post needs a title.'], 400);
    }

    $slug = makeSlug($mysqli, trim((string) ($_POST['slug'] ?? '')), $title, $id);

    if ($id) {
        $stmt = $mysqli->prepare(
            'UPDATE shrug_entries SET title = ?, slug = ?, content = ?, tags = ?, published = ?
             WHERE id = ?'
        );
        $stmt->bind_param('ssssii', $title, $slug, $content, $tags, $published, $id);
        $stmt->execute();
    } else {
        $stmt = $mysqli->prepare(
            'INSERT INTO shrug_entries (title, slug, content, tags, published, sort_order)
             VALUES (?, ?, ?, ?, ?, 0)'
        );
        $stmt->bind_param('ssssi', $title, $slug, $content, $tags, $published);
        $stmt->execute();
        $id = $mysqli->insert_id;
    }

    jsonResponse(['success' => true, 'id' => $id, 'slug' => $slug]);
}

if ($action === 'delete') {
    $id = (int) ($_POST['id'] ?? 0);
    if ($id < 1) {
        jsonResponse(['success' => false, 'message' => 'Which post?'], 400);
    }
    $stmt = $mysqli->prepare('DELETE FROM shrug_entries WHERE id = ?');
    $stmt->bind_param('i', $id);
    $stmt->execute();
    jsonResponse(['success' => true, 'deleted' => $stmt->affected_rows]);
}

jsonResponse(['success' => false, 'message' => 'Unknown action.'], 400);
