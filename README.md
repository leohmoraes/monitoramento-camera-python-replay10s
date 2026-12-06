# Replay

O gravador fica ligado perto das câmeras. Ele mantém em memória os quadros mais recentes de cada transmissão. Ao apertar um botão USB ou digitar o ID da câmera no terminal, o gravador salva os 10 segundos imediatamente anteriores à solicitação em MP4 e envia o clipe ao site PHP por HTTPS. O vídeo tem resolução de 640 × 360 ou 360 × 640, com H.264, sem áudio.

## 1. Site PHP

1. Envie a pasta `site` para a hospedagem PHP 8.1 ou superior. Configure a raiz pública do domínio para `site/public`. Em hospedagem compartilhada, se a raiz pública for fixa, coloque `common.php`, `config.php` e `limpar.php` um nível acima dela e copie apenas o conteúdo de `public` para a raiz pública.
2. Gere uma chave de upload de 32 bytes. No PHP, use `php -r "echo bin2hex(random_bytes(32)), PHP_EOL;"`. Defina a chave na variável `REPLAY_TOKEN` do processo PHP ou no campo `upload_token` de `site/config.php`.
3. Cadastre cada câmera em `site/config.php`. Use o mesmo ID no gravador. Os IDs aceitam letras minúsculas, números, hífen e sublinhado, com até 40 caracteres, começando por letra ou número. O campo `name` aparece na galeria e `keep` define o número máximo de clipes, com mínimo de um.
4. Dê permissão de escrita ao processo PHP para criar a pasta `site/dados`, ou aponte `REPLAY_STORAGE` para um diretório gravável fora da raiz pública. Configure o servidor web para aceitar o cabeçalho `Authorization` e corpos de requisição de pelo menos 25 MiB. O endpoint de envio é `https://SEU-DOMINIO/upload.php`, e a galeria fica em `https://SEU-DOMINIO/`.

O site apaga os clipes mais antigos após cada upload para aquela câmera. Para aplicar um limite reduzido de imediato, execute `php site/limpar.php` com o mesmo usuário e configuração de armazenamento do PHP web. Também é possível agendar esse comando no cron. A galeria e os downloads são públicos por padrão. Para uso privado, restrinja o acesso às páginas de visualização na hospedagem. O upload usa sua própria chave.

## 2. Gravador

O repositório contém o código-fonte. As pastas com executáveis abaixo fazem parte do pacote de distribuição.

- **Windows x64** — extraia a pasta inteira `gravador-windows`, incluindo `runtime`. Instale o FFmpeg com suporte a H.264/libx264 no PATH ou ponha `ffmpeg.exe` ao lado do executável e informe `"ffmpeg": "ffmpeg.exe"` no JSON. Execute `Gravador.exe`.
- **Linux x64** — o executável foi compilado e testado no Debian 13. Instale o FFmpeg e mantenha `gravador` e `gravador.json` na mesma pasta. Se necessário, faça `chmod +x gravador`. A partir dessa pasta, execute `./gravador`.
- **Código-fonte** — use Python 3.10 ou superior e FFmpeg. Para placas USB no modo joystick, instale a biblioteca com `python -m pip install pygame-ce`. Inicie com `python gravador.py --config gravador.json`.

Ao executar pelo código-fonte, copie `gravador.exemplo.json` para `gravador.json`. Edite esse arquivo na pasta do gravador. Defina `upload_url` e `upload_token` com os dados do site. Em `cameras`, informe a URL RTSP completa de cada câmera, incluindo usuário e senha se necessários. Use `orientation` como `horizontal` ou `vertical` e `rotation` como 0, 90, 180 ou 270 graus no sentido horário. O servidor PHP não precisa de acesso à rede das câmeras.

Para uma câmera ONVIF, ative o serviço na câmera e descubra a URL RTSP pelo painel do fabricante ou pelo utilitário incluído. Instale `python -m pip install onvif-zeep` e rode `python onvif_rtsp.py 192.168.1.20 --port 80 --user admin`. Escolha um perfil e use a URL retornada em `rtsp`. Se o perfil exigir autenticação, inclua as credenciais RTSP na URL. O utilitário consulta perfis Media do ONVIF. A câmera precisa disponibilizar um fluxo RTSP.

Para a marca dos patrocinadores, defina `"logo": "patrocinadores.png"` e coloque o PNG na pasta do JSON. Para vários patrocinadores, reúna as marcas numa imagem transparente. O FFmpeg grava a imagem no topo central do clipe.

## 3. Botão USB Arcade

Conecte uma placa USB que o sistema operacional reconheça como joystick. Execute `Gravador.exe --listar-botoes` no Windows ou `./gravador --listar-botoes` no Linux e pressione os botões. Copie do terminal o nome do dispositivo e o número do botão. Encerre com Ctrl+C e adicione os mapeamentos ao JSON.

```json
"arcade": [
  {"device": "USB Gamepad", "button": 0, "camera": "quadra"}
]
```

Use um número de botão diferente para cada câmera quando os controles reportarem o mesmo nome. Para testar sem a placa, digite `quadra` e pressione Enter no terminal do gravador. Se a placa emular teclado, o modo joystick requer que ela seja configurada como joystick HID.

Cada câmera precisa preencher o buffer após iniciar ou reconectar. Em caso de erro de rede, o gravador conserva os MP4 em `fila` e repete o envio. Mantenha espaço disponível se o servidor ficar fora do ar por muito tempo. O buffer padrão a 15 FPS consome cerca de 50 MiB por câmera, além da memória do FFmpeg. Use uma única instância por fila local e mantenha o relógio do computador sincronizado para que o site ordene os clipes pela data de acionamento.

## Estrutura

- `site/` contém o site pronto para hospedar.
- `gravador-windows/` contém o executável Windows x64 e o interpretador Python portátil.
- `gravador-linux/` contém o executável Linux x64.
- `gravador.py`, `onvif_rtsp.py` e `build/` contêm o código-fonte e o lançador Windows.

O envio usa o endpoint PHP incluído. Ele pode ser servido por um domínio com proxy Cloudflare, mantendo o armazenamento na hospedagem PHP.
