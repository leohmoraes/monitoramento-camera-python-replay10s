<?php
declare(strict_types=1);
require dirname(__DIR__) . '/common.php';

function reply(int $code, array $payload): never {
    http_response_code($code);
    header('Content-Type: application/json');
    echo json_encode($payload);
    exit;
}

if ($_SERVER['REQUEST_METHOD'] !== 'POST') {
    header('Allow: POST');
    reply(405, ['error' => 'Método inválido']);
}
$token = $config['upload_token'];
if ($token === 'SUBSTITUA_PELO_TOKEN_DO_SERVIDOR' || strlen($token) < 32) {
    reply(503, ['error' => 'Configure a chave de upload']);
}
if (!hash_equals('Bearer ' . $token, $_SERVER['HTTP_AUTHORIZATION'] ?? '')) {
    reply(401, ['error' => 'Chave inválida']);
}
$id = $_SERVER['HTTP_X_CAMERA_ID'] ?? '';
$name = $_SERVER['HTTP_X_CLIP_ID'] ?? '';
if (!camera_exists($id) || !clip_valid($name)) {
    reply(400, ['error' => 'Câmera ou clipe inválido']);
}
if (($_SERVER['CONTENT_TYPE'] ?? '') !== 'video/mp4') {
    reply(415, ['error' => 'Envie um MP4']);
}
$length = filter_var($_SERVER['CONTENT_LENGTH'] ?? '', FILTER_VALIDATE_INT);
if (!$length || $length < 12 || $length > $config['max_bytes']) {
    reply(413, ['error' => 'Tamanho inválido']);
}
$dir = camera_dir($id);
if (!is_dir($dir) && !@mkdir($dir, 0750, true) && !is_dir($dir)) {
    reply(500, ['error' => 'Armazenamento indisponível']);
}

function save_clip(string $dir, string $id, string $name, int $length): int {
    $tmp = tempnam($dir, '.upload-');
    if ($tmp === false) {
        return 500;
    }
    try {
        $input = fopen('php://input', 'rb');
        $output = fopen($tmp, 'w+b');
        if (!$input || !$output) {
            return 500;
        }
        $count = stream_copy_to_stream($input, $output, $length + 1);
        rewind($output);
        $prefix = fread($output, 12);
        fclose($input);
        fclose($output);
        if ($count !== $length || substr($prefix, 4, 4) !== 'ftyp') {
            return 400;
        }
        $lock = fopen($dir . '/.lock', 'c');
        if (!$lock) {
            return 500;
        }
        try {
            if (!flock($lock, LOCK_EX)) {
                return 500;
            }
            $target = $dir . '/' . $name;
            if (!is_file($target) && !rename($tmp, $target)) {
                return 500;
            }
            return retain($id) ? 200 : 500;
        } finally {
            fclose($lock);
        }
    } finally {
        if (is_file($tmp)) {
            unlink($tmp);
        }
    }
}

$status = save_clip($dir, $id, $name, $length);
reply($status, $status === 200 ? ['clip' => $name] : ['error' => 'Falha ao salvar MP4']);
