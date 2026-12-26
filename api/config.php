<?php
error_reporting(0);
ini_set('display_errors', 0);

session_start([
    'cookie_httponly' => true,
    'cookie_samesite' => 'Lax',
    'cookie_secure' => isset($_SERVER['HTTPS']),
]);

// Load .env from parent directory
$envFile = dirname(__DIR__) . '/.env';
if (file_exists($envFile)) {
    $lines = file($envFile, FILE_IGNORE_NEW_LINES | FILE_SKIP_EMPTY_LINES);
    foreach ($lines as $line) {
        $line = trim($line);
        if ($line === '' || $line[0] === '#') continue;
        if (strpos($line, '=') !== false) {
            [$key, $value] = explode('=', $line, 2);
            $_ENV[trim($key)] = trim($value);
        }
    }
}

$dbHost = $_ENV['DB_PROD_HOST'] ?? 'localhost';
$dbUser = $_ENV['DB_PROD_USER'] ?? 'portfolio_user';
$dbPass = $_ENV['DB_PROD_PASS'] ?? '';
$dbName = $_ENV['DB_PROD_NAME'] ?? 'portfolio';

$mysqli = new mysqli($dbHost, $dbUser, $dbPass, $dbName);

if ($mysqli->connect_error) {
    http_response_code(500);
    echo json_encode(['success' => false, 'message' => 'Database connection failed']);
    exit;
}

$mysqli->set_charset('utf8mb4');

header('Content-Type: application/json');

/*
 * Every PHP app on crbntyp.com shares one session, so the key has to be ours
 * alone. This used to check `user_id`, which trckr also sets, for anyone with a
 * Google account. Only login.php may set `portfolio_admin`.
 */
function requireAuth() {
    if (!isset($_SESSION['portfolio_admin'])) {
        http_response_code(401);
        echo json_encode(['success' => false, 'message' => 'Unauthorized']);
        exit;
    }
}

function jsonResponse($data, $code = 200) {
    http_response_code($code);
    echo json_encode($data);
    exit;
}

/**
 * A post's slug is derived from the title unless one is given, and must be
 * unique. Shared by blog-admin.php (the editor) and blog-publish.php (the
 * scheduled writer), so both name posts by the same rule.
 */
function makeSlug(mysqli $db, string $wanted, string $fallback, ?int $ignoreId): string
{
    $base = strtolower(trim(preg_replace('/[^a-z0-9]+/i', '-', $wanted !== '' ? $wanted : $fallback), '-'));
    $base = mb_substr($base, 0, 200) ?: 'post';

    $slug = $base;
    $suffix = 2;
    while (true) {
        $sql = 'SELECT id FROM shrug_entries WHERE slug = ?' . ($ignoreId ? ' AND id <> ?' : '');
        $stmt = $db->prepare($sql);
        if ($ignoreId) {
            $stmt->bind_param('si', $slug, $ignoreId);
        } else {
            $stmt->bind_param('s', $slug);
        }
        $stmt->execute();
        if (!$stmt->get_result()->fetch_row()) {
            return $slug;
        }
        // Taken — walk until it is not. Slugs are addresses; two posts cannot
        // share one, and silently overwriting the other post is not an option.
        $slug = $base . '-' . $suffix++;
    }
}
