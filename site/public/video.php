<?php
declare(strict_types=1);
require dirname(__DIR__) . '/common.php';

$id = $_GET['camera'] ?? '';
$name = $_GET['clip'] ?? '';
if (!in_array($_SERVER['REQUEST_METHOD'], ['GET', 'HEAD'], true)) {
    header('Allow: GET, HEAD');
    http_response_code(405);
    exit;
}
if (!is_string($id) || !is_string($name) || !camera_exists($id) || !clip_valid($name)) {
    http_response_code(404);
    exit;
}
$file = @fopen(camera_dir($id) . '/' . $name, 'rb');
if (!$file) {
    http_response_code(404);
    exit;
}
$size = fstat($file)['size'];
$start = 0;
$end = $size - 1;
$range = $_SERVER['HTTP_RANGE'] ?? '';
header('Accept-Ranges: bytes');
if ($range !== '') {
    $valid = preg_match('/\Abytes=([0-9]*)-([0-9]*)\z/', $range, $match);
    if ($valid && $match[1] !== '') {
        $start = (int)$match[1];
        $end = $match[2] === '' ? $end : min($end, (int)$match[2]);
    } elseif ($valid && (int)$match[2] > 0) {
        $start = max(0, $size - (int)$match[2]);
    } else {
        $valid = false;
    }
    if (!$valid || $end < $start) {
        header("Content-Range: bytes */$size");
        http_response_code(416);
        exit;
    }
    header("Content-Range: bytes $start-$end/$size");
    http_response_code(206);
}
header('Content-Type: video/mp4');
header('X-Content-Type-Options: nosniff');
header('Cache-Control: no-cache');
header('Content-Length: ' . ($end - $start + 1));
if (isset($_GET['download'])) {
    header('Content-Disposition: attachment; filename="' . $name . '"');
}
if ($_SERVER['REQUEST_METHOD'] === 'GET') {
    fseek($file, $start);
    stream_copy_to_stream($file, fopen('php://output', 'wb'), $end - $start + 1);
}
fclose($file);
