<?php
/*
 * One project's case study.
 *
 *   GET project.php?id=<ref>
 *
 * The list, and everything a project says about itself outside the case study,
 * is work.php. Hidden projects answer 404 here as they are missing from there,
 * unless ?draft is asked for by someone signed in.
 */

require_once __DIR__ . '/config.php';
require_once __DIR__ . '/work-schema.php';

ensureWorkTable($mysqli);

$ref = (string) ($_GET['id'] ?? '');

$stmt = $mysqli->prepare('SELECT modules, tools FROM work_items WHERE ? IN (source_ref, old_ref) AND (visible = 1 OR ' . (showingDrafts() ? 'source = "work"' : '0') . ')');
$stmt->bind_param('s', $ref);
$stmt->execute();
$row = $stmt->get_result()->fetch_assoc();
if (!$row) {
    jsonResponse(['error' => 'No project with that id.'], 404);
}

jsonResponse(['data' => [
    'modules' => json_decode($row['modules'] ?: '[]', true) ?: [],
    'tools' => splitTags($row['tools']),
]]);
