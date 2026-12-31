<?php
/*
 * What a case study is allowed to be, and how one is stored.
 *
 * A case study is a list of blocks:
 *
 *   {type: "text",       html}
 *   {type: "image",      url, width, height, caption}
 *   {type: "collection", rows: [[{url, width, height, flex}]], caption}
 *   {type: "collection", phones: true, rows: [[{url, width, height, bar?}]], caption}
 *   {type: "video",      url, poster}
 *
 * A set with phones is drawn as iPhones holding those screenshots, on yellow. The
 * project's own colour goes in place of true: phones: "#e6007e".
 *
 * Every picture is a file in uploads/work, in two sizes: <name>.webp at up to
 * 2400 wide, and small/<name>.webp at up to 900 for grids.
 */

const WORK_DIR = __DIR__ . '/../uploads/work';
const WORK_URL = '/portfolio/uploads/work';
const WORK_LARGE = 2400;
const WORK_SMALL = 900;
// Edge to edge on the project page, so twice the width of a big monitor.
const WORK_BANNER = 4096;

/*
 * How wide a row of a set is. A square is 260 units, so five to a row; the
 * numbers are the ones the first sets were laid out with, kept so a set edited
 * here packs the way it always did.
 */
const SET_ROW = 1300;
const SET_UNIT = 260;

/** Only files this site serves. A picture hosted elsewhere is how it all broke before. */
function ownUpload(?string $url): bool
{
    return is_string($url)
        && preg_match('#^/portfolio/uploads/[A-Za-z0-9._/-]+$#', $url) === 1
        && !str_contains($url, '..');
}

/** The same picture at the size a place needs. Anything outside uploads/work has only the one. */
function workImage(string $url, bool $small): string
{
    if (!preg_match('#^(' . preg_quote(WORK_URL, '#') . '/[A-Za-z0-9_-]+)/(?:small/)?([A-Za-z0-9._-]+)$#', $url, $m)) {
        return $url;
    }
    return $m[1] . ($small ? '/small/' : '/') . $m[2];
}

/** Pictures into justified rows, each row one height. Four or more across use the small file. */
function packSet(array $items): array
{
    $rows = [];
    $row = [];
    $width = 0.0;
    foreach ($items as $item) {
        $item['flex'] = round(SET_UNIT * $item['width'] / $item['height'], 3);
        if ($row && $width + $item['flex'] > SET_ROW) {
            $rows[] = $row;
            $row = [];
            $width = 0.0;
        }
        $row[] = $item;
        $width += $item['flex'];
    }
    if ($row) {
        $rows[] = $row;
    }
    foreach ($rows as &$line) {
        foreach ($line as &$entry) {
            $entry['url'] = workImage($entry['url'], count($line) > 3);
        }
        unset($entry);
    }
    unset($line);
    return $rows;
}

/**
 * A screenshot for a phone. One the shape of an iPhone's whole screen has its
 * status bar in it already. Anything else is a web page, so it also gets the
 * colour of its top corner, for the page to draw a status bar in.
 */
function phoneScreen(array $picture): array
{
    // Sideways, from a game: shown wider than the small copy is.
    if ($picture['width'] > $picture['height'] * 2) {
        return $picture;
    }
    $picture['url'] = workImage($picture['url'], true);
    $ratio = $picture['height'] / $picture['width'];
    if ($ratio < 2.1 || $ratio > 2.2) {
        $image = str_starts_with($picture['url'], WORK_URL . '/')
            ? @imagecreatefromwebp(WORK_DIR . substr($picture['url'], strlen(WORK_URL))) : false;
        $picture['bar'] = sprintf('#%06x', $image ? imagecolorat($image, 2, 2) & 0xFFFFFF : 0);
    }
    return $picture;
}

/** Text is markup, so it is cut back to the tags that carry meaning, and no attributes but a link's address. */
function cleanText(string $html): string
{
    $allowed = '<p><br><strong><b><em><i><u><a><ul><ol><li><h2><h3><h4><blockquote><code>';
    // A dropped block tag leaves a space, or two paragraphs run into one word.
    $html = preg_replace('#</?(div|section|article|header|footer|table|tbody|tr|td|th)\b[^>]*>#i', ' ', $html);
    $html = strip_tags($html, $allowed);
    $html = preg_replace_callback('#<a\b[^>]*>#i', static function ($match) {
        if (preg_match('#href\s*=\s*["\']([^"\']+)["\']#i', $match[0], $href)
            && preg_match('#^(https?:)?//#i', $href[1])) {
            return '<a href="' . htmlspecialchars($href[1], ENT_QUOTES, 'UTF-8', false) . '" target="_blank" rel="noopener">';
        }
        return '<a>';
    }, $html);
    $html = preg_replace('#<(?!a\b)([a-z0-9]+)\b[^>]*>#i', '<$1>', $html);
    return trim($html);
}

/**
 * Blocks as they arrive, checked and put in the stored shape. Throws with a
 * sentence worth showing rather than dropping a block nobody would miss until
 * later.
 */
function cleanModules(array $blocks): array
{
    $picture = static function ($p): array {
        if (!is_array($p) || !ownUpload($p['url'] ?? null)) {
            throw new InvalidArgumentException('Every picture has to be one uploaded here.');
        }
        $w = (int) ($p['width'] ?? 0);
        $h = (int) ($p['height'] ?? 0);
        if ($w < 1 || $h < 1) {
            throw new InvalidArgumentException('A picture arrived without its size.');
        }
        return ['url' => $p['url'], 'width' => $w, 'height' => $h];
    };
    $caption = static fn($b): string => trim((string) ($b['caption'] ?? ''));

    $out = [];
    foreach ($blocks as $block) {
        $type = is_array($block) ? ($block['type'] ?? '') : '';
        if ($type === 'text') {
            $html = cleanText((string) ($block['html'] ?? ''));
            if ($html !== '') {
                $out[] = ['type' => 'text', 'html' => $html];
            }
        } elseif ($type === 'image') {
            $p = $picture($block);
            $p['url'] = workImage($p['url'], false);
            $out[] = ['type' => 'image'] + $p + ['caption' => $caption($block)];
        } elseif ($type === 'collection') {
            $rows = [];
            foreach ((array) ($block['rows'] ?? []) as $row) {
                $line = [];
                foreach ((array) $row as $p) {
                    $line[] = $picture($p) + ['flex' => (float) ($p['flex'] ?? 1)];
                }
                if ($line) {
                    $rows[] = $line;
                }
            }
            if (!empty($block['phones']) && $rows) {
                $screens = array_map(static fn($p) => phoneScreen($picture($p)), array_merge(...$rows));
                $colour = strtolower((string) $block['phones']);
                $out[] = [
                    'type' => 'collection', 'phones' => preg_match('/^#[0-9a-f]{6}$/', $colour) ? $colour : true,
                    'rows' => [$screens], 'caption' => $caption($block),
                ];
                continue;
            }
            // Only a set that changed is packed again; one nobody touched keeps its rows.
            if (!empty($block['repack']) && $rows) {
                $rows = packSet(array_merge(...$rows));
            }
            if ($rows) {
                $out[] = ['type' => 'collection', 'rows' => $rows, 'caption' => $caption($block)];
            }
        } elseif ($type === 'video') {
            if (!ownUpload($block['url'] ?? null)) {
                throw new InvalidArgumentException('A video has to be one uploaded here.');
            }
            $out[] = ['type' => 'video', 'url' => $block['url'], 'poster' => ownUpload($block['poster'] ?? null) ? $block['poster'] : ''];
        } else {
            throw new InvalidArgumentException('There is a block here of a kind this site does not know.');
        }
    }
    return $out;
}

/** An id for the address, from the title: "Snsbl Sccr" is #/project/snsbl-sccr. */
function workRef(mysqli $db, string $title): string
{
    // Accents come off rather than turning into gaps: "Tést" is test, not t-st.
    $plain = html_entity_decode(preg_replace(
        '/&([a-z]{1,2})(?:acute|grave|circ|tilde|uml|ring|cedil|slash|lig);/i', '$1', htmlentities($title, ENT_NOQUOTES, 'UTF-8')
    ), ENT_NOQUOTES, 'UTF-8');
    $base = trim(substr(strtolower(trim(preg_replace('/[^a-z0-9]+/i', '-', $plain), '-')), 0, 56), '-') ?: 'project';
    $ref = $base;
    $stmt = $db->prepare('SELECT 1 FROM work_items WHERE ? IN (source_ref, old_ref)');
    for ($n = 2; ; $n++) {
        $stmt->bind_param('s', $ref);
        $stmt->execute();
        if (!$stmt->get_result()->fetch_row()) {
            return $ref;
        }
        $ref = "{$base}-{$n}";
    }
}

/**
 * One uploaded picture into both sizes. Returns the block's fields, or throws
 * with the reason. The phone's own rotation is applied, since WebP drops it.
 */
function storeWorkImage(string $path, string $ref, int $widest = WORK_LARGE): array
{
    $info = @getimagesize($path);
    $readers = [
        IMAGETYPE_JPEG => 'imagecreatefromjpeg', IMAGETYPE_PNG => 'imagecreatefrompng', IMAGETYPE_WEBP => 'imagecreatefromwebp',
    ];
    if (!$info || !isset($readers[$info[2]])) {
        throw new InvalidArgumentException('Images only (jpg, png, webp).');
    }
    // Decoded, a picture is far bigger than its file, and a whole page captured
    // on a retina screen is a tall one. This much covers those; more is refused
    // here rather than left to fall over.
    if ($info[0] * $info[1] > 36_000_000) {
        throw new InvalidArgumentException('That image is too big to work with. Keep it under 36 million pixels, about 6000 by 6000.');
    }
    if ($info[1] * min(1, $widest / $info[0]) > 16000) {
        throw new InvalidArgumentException('That image is too tall. Cut it into two.');
    }
    ini_set('memory_limit', '512M');
    $image = @$readers[$info[2]]($path);
    if (!$image) {
        throw new InvalidArgumentException('That image could not be read.');
    }
    imagepalettetotruecolor($image);
    if ($info[2] === IMAGETYPE_JPEG && function_exists('exif_read_data')) {
        $turn = [3 => 180, 6 => -90, 8 => 90][(@exif_read_data($path)['Orientation'] ?? 1)] ?? 0;
        if ($turn) {
            $image = imagerotate($image, $turn, 0);
        }
    }

    $dir = WORK_DIR . '/' . $ref;
    if (!is_dir($dir . '/small') && !@mkdir($dir . '/small', 0755, true)) {
        throw new RuntimeException('The uploads directory could not be written to.');
    }
    // Named for what is in it, so the same picture sent twice is one file.
    $name = substr(sha1_file($path), 0, 16) . '.webp';
    $size = [];
    foreach ([$widest => '', WORK_SMALL => 'small/'] as $max => $sub) {
        $copy = imagesx($image) > $max ? imagescale($image, $max, -1, IMG_BICUBIC) : $image;
        imagesavealpha($copy, true);
        if (!imagewebp($copy, "{$dir}/{$sub}{$name}", $sub ? 80 : 84)) {
            throw new RuntimeException('The picture could not be saved.');
        }
        @chmod("{$dir}/{$sub}{$name}", 0644);
        $size = $size ?: [imagesx($copy), imagesy($copy)];
    }
    return ['url' => WORK_URL . "/{$ref}/{$name}", 'width' => $size[0], 'height' => $size[1]];
}
