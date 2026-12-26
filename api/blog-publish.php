<?php
/*
 * Writing, from a machine. The scheduled writer has no browser and so no
 * session; it carries a token instead, and the token buys far less than a
 * login does.
 *
 *   POST blog-publish.php   JSON {title, content, tags?, slug?, published?}
 *
 * It can add a post. It cannot edit one, delete one, or list drafts — those
 * stay in blog-admin.php, behind the session.
 *
 * Two switches live in the server's .env, never in this repo:
 *
 *   BLOG_PUBLISH_TOKEN   the secret. Unset means this endpoint is off.
 *   BLOG_PUBLISH_LIVE    "1" lets a post go straight out. Anything else and
 *                        every post lands as a draft, whatever the caller asks
 *                        for — the writer reads the open web, so the choice to
 *                        publish unseen is made here, not in its request.
 */

require_once __DIR__ . '/config.php';

/** The tags a post body may contain. Everything else is dropped, text kept. */
const POST_TAGS = ['p', 'h3', 'h4', 'a', 'strong', 'em', 'ul', 'ol', 'li', 'blockquote', 'code', 'br', 'hr'];

/**
 * The body is shown on the site as first-party HTML, so nothing gets through
 * that the editor would not produce: a short list of tags, no attributes at
 * all, except an http(s) href on a link. Every tag is rebuilt from its name
 * rather than cleaned in place, so there is nothing left over to slip past.
 */
function cleanPostHtml(string $html): string
{
    // strip_tags() keeps what was between the tags, which for these is code.
    $html = preg_replace('#<(script|style)\b[^>]*>.*?</\1\s*>#is', '', $html);
    $html = strip_tags($html, POST_TAGS);

    return preg_replace_callback('/<(\/?)([a-z0-9]+)\b([^>]*)>/i', function (array $m): string {
        [, $closing, $name, $rest] = $m;
        $name = strtolower($name);

        if (!in_array($name, POST_TAGS, true)) {
            return '';
        }
        if ($closing === '/') {
            return "</$name>";
        }
        if ($name === 'a') {
            $found = preg_match('/\bhref\s*=\s*(?:"([^"]*)"|\'([^\']*)\')/i', $rest, $h);
            $href = $found ? trim(html_entity_decode($h[1] !== '' ? $h[1] : ($h[2] ?? ''), ENT_QUOTES | ENT_HTML5)) : '';
            if (!preg_match('#^https?://#i', $href)) {
                return '<a>';
            }
            return '<a href="' . htmlspecialchars($href, ENT_QUOTES | ENT_HTML5) . '">';
        }
        return "<$name>";
    }, $html);
}

/**
 * Bearer header first. Apache keeps Authorization out of $_SERVER unless it is
 * Basic or Digest, so ask Apache for the raw header as well; and take a plain
 * X-Publish-Token header for any setup where neither route delivers it.
 */
function presentedToken(): string
{
    $auth = $_SERVER['HTTP_AUTHORIZATION'] ?? $_SERVER['REDIRECT_HTTP_AUTHORIZATION'] ?? '';
    if ($auth === '' && function_exists('getallheaders')) {
        foreach (getallheaders() as $name => $value) {
            if (strcasecmp($name, 'Authorization') === 0) {
                $auth = $value;
                break;
            }
        }
    }
    if (preg_match('/^Bearer\s+(\S+)$/i', trim($auth), $m)) {
        return $m[1];
    }
    return trim($_SERVER['HTTP_X_PUBLISH_TOKEN'] ?? '');
}

$expected = trim($_ENV['BLOG_PUBLISH_TOKEN'] ?? '');
if ($expected === '') {
    jsonResponse(['success' => false, 'message' => 'Publishing by token is switched off.'], 503);
}
if (!hash_equals($expected, presentedToken())) {
    jsonResponse(['success' => false, 'message' => 'Unauthorized'], 401);
}
if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    jsonResponse(['success' => false, 'message' => 'POST a post.'], 405);
}

$input = json_decode(file_get_contents('php://input'), true);
if (!is_array($input)) {
    jsonResponse(['success' => false, 'message' => 'The body must be JSON.'], 400);
}

$title = trim(strip_tags((string) ($input['title'] ?? '')));
$content = trim(cleanPostHtml((string) ($input['content'] ?? '')));
$tags = trim(strip_tags(is_array($input['tags'] ?? null) ? implode(', ', $input['tags']) : (string) ($input['tags'] ?? '')));

if ($title === '' || mb_strlen($title) > 200) {
    jsonResponse(['success' => false, 'message' => 'A post needs a title of 200 characters or fewer.'], 400);
}
if (trim(strip_tags($content)) === '' || strlen($content) > 60000) {
    jsonResponse(['success' => false, 'message' => 'A post needs a body, and one under 60KB.'], 400);
}

// A retry after a timeout must not leave two copies of the same post.
$stmt = $mysqli->prepare('SELECT id, slug FROM shrug_entries WHERE title = ? LIMIT 1');
$stmt->bind_param('s', $title);
$stmt->execute();
if ($twin = $stmt->get_result()->fetch_assoc()) {
    jsonResponse([
        'success' => false,
        'message' => 'A post with that title already exists.',
        'id' => (int) $twin['id'],
        'slug' => $twin['slug'],
    ], 409);
}

$live = ($_ENV['BLOG_PUBLISH_LIVE'] ?? '') === '1';
$published = ($live && !empty($input['published'])) ? 1 : 0;
$slug = makeSlug($mysqli, trim((string) ($input['slug'] ?? '')), $title, null);

$stmt = $mysqli->prepare(
    'INSERT INTO shrug_entries (title, slug, content, tags, published, sort_order)
     VALUES (?, ?, ?, ?, ?, 0)'
);
$stmt->bind_param('ssssi', $title, $slug, $content, $tags, $published);
$stmt->execute();

jsonResponse([
    'success' => true,
    'id' => $mysqli->insert_id,
    'slug' => $slug,
    'published' => (bool) $published,
    // Said out loud, so a caller that asked for live and got a draft knows why.
    'note' => $published ? 'Live.' : ($live ? 'Saved as a draft, as asked.' : 'Saved as a draft: live publishing is switched off on the server.'),
], 201);
