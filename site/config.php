<?php
return [
    'upload_token' => getenv('REPLAY_TOKEN') ?: 'SUBSTITUA_PELO_TOKEN_DO_SERVIDOR',
    'storage' => getenv('REPLAY_STORAGE') ?: __DIR__ . '/dados',
    'max_bytes' => 25 * 1024 * 1024,
    'cameras' => [
        'quadra' => ['name' => 'Quadra principal', 'keep' => 20],
    ],
];
