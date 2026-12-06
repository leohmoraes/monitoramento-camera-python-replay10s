<?php
declare(strict_types=1);

if (PHP_SAPI !== 'cli') {
    http_response_code(404);
    exit;
}
require __DIR__ . '/common.php';

$failed = false;
foreach ($config['cameras'] as $key => $camera) {
    $id = (string)$key;
    if (!camera_exists($id) || !is_dir(camera_dir($id))) {
        continue;
    }
    $lock = fopen(camera_dir($id) . '/.lock', 'c');
    if (!$lock || !flock($lock, LOCK_EX) || !retain($id)) {
        fwrite(STDERR, "Falha na limpeza de $id\n");
        $failed = true;
    }
    if ($lock) {
        fclose($lock);
    }
}
exit($failed ? 1 : 0);
