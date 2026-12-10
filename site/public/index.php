<?php
declare(strict_types=1);
require dirname(__DIR__) . '/common.php';

function esc(string $value): string {
    return htmlspecialchars($value, ENT_QUOTES | ENT_SUBSTITUTE, 'UTF-8');
}

$selected = $_GET['camera'] ?? (string)array_key_first($config['cameras']);
if (!is_string($selected) || !camera_exists($selected)) {
    http_response_code(404);
    $selected = null;
}
$recordings = $selected === null ? [] : array_slice(clips($selected), 0, max(1, (int)$config['cameras'][$selected]['keep']));
?>
<!doctype html>
<html lang="pt-BR">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Replay · Galeria de câmeras</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
<header><a href="./" class="brand"><span aria-hidden="true">▶</span> Replay</a></header>
<main>
  <div class="intro"><h1>Galeria de câmeras</h1></div>
  <nav aria-label="Câmeras">
    <?php foreach ($config['cameras'] as $key => $camera): ?>
    <a href="?camera=<?= esc((string)$key) ?>" <?= (string)$key === $selected ? 'aria-current="page"' : '' ?>><?= esc($camera['name']) ?></a>
    <?php endforeach ?>
  </nav>
  <?php if ($selected !== null): ?>
  <div class="section"><h2><?= esc($config['cameras'][$selected]['name']) ?></h2><small><?= count($recordings) ?> <?= count($recordings) === 1 ? 'gravação' : 'gravações' ?></small></div>
  <?php endif ?>
  <?php if (!$recordings): ?>
    <p class="empty"><?= $selected === null ? 'Selecione uma câmera disponível.' : 'Nenhuma gravação disponível para esta câmera.' ?></p>
  <?php else: ?>
    <div class="grid">
    <?php foreach ($recordings as $name):
        $url = 'video.php?' . http_build_query(['camera' => $selected, 'clip' => $name]);
        $stamp = DateTimeImmutable::createFromFormat('Ymd\THisu\Z', substr($name, 0, 22), new DateTimeZone('UTC'));
        $local = $stamp ? $stamp->setTimezone(new DateTimeZone('America/Sao_Paulo')) : null;
        ?>
      <article>
        <video controls playsinline preload="metadata" src="<?= esc($url) ?>" aria-label="Gravação de <?= esc($local ? $local->format('d/m/Y H:i:s') : $name) ?>"></video>
        <div class="details">
          <span><?= esc($local ? $local->format('d/m/Y · H:i:s') : $name) ?></span>
          <a href="<?= esc($url . '&download=1') ?>">Baixar MP4</a>
        </div>
      </article>
    <?php endforeach ?>
    </div>
  <?php endif ?>
</main>
</body>
</html>
