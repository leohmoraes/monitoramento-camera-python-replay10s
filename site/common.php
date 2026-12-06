<?php
declare(strict_types=1);

$config = require __DIR__ . '/config.php';

function camera_dir(string $id): string {
    global $config;
    return rtrim($config['storage'], '/\\') . '/' . $id;
}

function camera_exists(string $id): bool {
    global $config;
    return preg_match('/\A[a-z0-9][a-z0-9_-]{0,39}\z/', $id) === 1
        && isset($config['cameras'][$id]);
}

function clip_valid(string $name): bool {
    return preg_match('/\A[0-9]{8}T[0-9]{12}Z-[a-f0-9]{32}\.mp4\z/', $name) === 1;
}

function clips(string $id): array {
    $files = glob(camera_dir($id) . '/*.mp4') ?: [];
    $names = array_filter(array_map('basename', $files), 'clip_valid');
    rsort($names, SORT_STRING);
    return $names;
}

function retain(string $id): bool {
    global $config;
    foreach (array_slice(clips($id), max(1, (int)$config['cameras'][$id]['keep'])) as $name) {
        if (!unlink(camera_dir($id) . '/' . $name)) {
            return false;
        }
    }
    return true;
}
