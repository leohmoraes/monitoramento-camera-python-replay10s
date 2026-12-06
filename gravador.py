"""Buffer RTSP em memória, acionamento e fila persistente de upload."""
import argparse
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from uuid import uuid4

SECONDS = 10
IDENTIFIER = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
CLIP = re.compile(r"\d{8}T\d{12}Z-[a-f0-9]{32}\.mp4")
LOG = logging.getLogger("gravador")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def ffmpeg_environment():
    env = os.environ.copy()
    if sys.platform.startswith("linux") and getattr(sys, "frozen", False):
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        if original is None:
            env.pop("LD_LIBRARY_PATH", None)
        else:
            env["LD_LIBRARY_PATH"] = original
    return env


class Camera:
    def __init__(self, key, config, ffmpeg):
        self.key = key
        self.ffmpeg = ffmpeg
        self.url = config["rtsp"]
        if urlsplit(self.url).scheme not in ("rtsp", "rtsps"):
            raise ValueError(f"Informe uma URL RTSP para {key}")
        self.fps = int(config.get("fps", 15))
        self.rotation = int(config.get("rotation", 0))
        orientation = config.get("orientation", "horizontal")
        if orientation not in ("vertical", "horizontal"):
            raise ValueError(f"Orientação inválida para {key}")
        self.width, self.height = (360, 640) if orientation == "vertical" else (640, 360)
        if self.rotation not in (0, 90, 180, 270) or not 5 <= self.fps <= 30:
            raise ValueError(f"Rotação ou FPS inválido para {key}")
        self.frames = deque(maxlen=self.fps * SECONDS)
        self.lock = threading.Lock()
        self.latest = None

    def capture(self, stop):
        rotation = {0: "", 90: "transpose=clock,", 180: "hflip,vflip,", 270: "transpose=cclock,"}
        w, h = self.width, self.height
        filters = (f"{rotation[self.rotation]}fps={self.fps},"
                   f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                   f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1")
        command = [self.ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error",
                   "-rtsp_transport", "tcp", "-timeout", "5000000", "-noautorotate",
                   "-i", self.url, "-an", "-sn", "-dn", "-filter_threads", "1",
                   "-vf", filters, "-c:v", "rawvideo", "-threads", "1",
                   "-pix_fmt", "yuv420p", "-f", "rawvideo", "pipe:1"]
        size = w * h * 3 // 2
        while not stop.is_set():
            try:
                with subprocess.Popen(command, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, env=ffmpeg_environment()) as stream:
                    # O tempo limite RTSP interrompe a leitura se a câmera parar de enviar dados.
                    try:
                        while not stop.is_set():
                            frame = stream.stdout.read(size)
                            if len(frame) != size:
                                break
                            now = time.monotonic()
                            with self.lock:
                                if self.latest is not None and now - self.latest > 2:
                                    self.frames.clear()
                                self.frames.append(frame)
                                self.latest = now
                    finally:
                        if stream.poll() is None:
                            stream.kill()
            except OSError:
                LOG.error("%s: não foi possível iniciar FFmpeg", self.key)
            with self.lock:
                self.frames.clear()
                self.latest = None
            if not stop.is_set():
                LOG.warning("%s: conexão interrompida, reconectando", self.key)
                stop.wait(2)

    def snapshot(self):
        with self.lock:
            if len(self.frames) != self.frames.maxlen or time.monotonic() - self.latest > 2:
                return None
            return tuple(self.frames)


def encode(camera, frames, directory, clip_id, logo):
    tmp = directory / (clip_id + ".part")
    target = directory / clip_id
    command = [camera.ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
               "-f", "rawvideo", "-pix_fmt", "yuv420p", "-video_size",
               f"{camera.width}x{camera.height}", "-framerate", str(camera.fps), "-i", "pipe:0"]
    if logo:
        width = round(camera.width * .30)
        height = round(camera.height * .15)
        command += [
            "-i", str(logo), "-filter_complex_threads", "1", "-filter_complex",
            f"[1:v]scale={width}:{height}:force_original_aspect_ratio=decrease,format=rgba[logo];"
            "[0:v][logo]overlay=(W-w)/2:16[out]", "-map", "[out]",
        ]
    command += ["-an", "-c:v", "libx264", "-threads", "2", "-preset", "veryfast",
                "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-f", "mp4", str(tmp)]
    try:
        directory.mkdir(parents=True, exist_ok=True)
        # Arquivo temporário só entra na fila quando a codificação termina.
        with subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              env=ffmpeg_environment()) as encoder:
            timer = threading.Timer(60, encoder.kill)
            timer.start()
            try:
                with encoder.stdin:
                    for frame in frames:
                        encoder.stdin.write(frame)
                if encoder.wait() != 0:
                    raise RuntimeError("FFmpeg falhou na codificação")
            finally:
                timer.cancel()
        tmp.replace(target)
        LOG.info("%s: clipe criado, aguardando upload", camera.key)
    finally:
        tmp.unlink(missing_ok=True)


def upload_loop(directory, url, token, stop, opener):
    retries = {}
    while not stop.is_set():
        for path in sorted(directory.glob("*/*.mp4")):
            if stop.is_set():
                return
            if not CLIP.fullmatch(path.name) or not IDENTIFIER.fullmatch(path.parent.name):
                continue
            deadline, delay = retries.get(path, (0, 2))
            if time.monotonic() < deadline:
                continue
            try:
                with path.open("rb") as video:
                    request = Request(url, data=video, method="POST", headers={
                        "Authorization": f"Bearer {token}", "Content-Type": "video/mp4",
                        "Content-Length": str(path.stat().st_size),
                        "X-Camera-Id": path.parent.name, "X-Clip-Id": path.name,
                    })
                    with opener.open(request, timeout=30) as response:
                        if json.load(response).get("clip") != path.name:
                            raise ValueError("Resposta do servidor inesperada")
                path.unlink()
                retries.pop(path, None)
                LOG.info("%s: upload concluído (%s)", path.parent.name, path.name)
            except Exception as error:
                retries[path] = (time.monotonic() + delay, min(delay * 2, 300))
                LOG.warning("%s: upload será repetido (%s)", path.parent.name,
                            getattr(error, "code", type(error).__name__))
        stop.wait(1)


def console(trigger):
    while True:
        try:
            trigger(input().strip())
        except (EOFError, OSError):
            return


def arcade(config, trigger, stop):
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
    import pygame

    pygame.display.init()
    pygame.display.set_mode((1, 1), pygame.HIDDEN)
    pygame.joystick.init()
    devices = {}
    bindings = {(item["device"], int(item["button"])): item["camera"] for item in config}
    try:
        while not stop.wait(.02):
            for event in pygame.event.get():
                if event.type == pygame.JOYDEVICEADDED:
                    device = pygame.joystick.Joystick(event.device_index)
                    devices[device.get_instance_id()] = device
                    LOG.info("Controle USB: %s (%d botões)", device.get_name(), device.get_numbuttons())
                elif event.type == pygame.JOYDEVICEREMOVED:
                    devices.pop(event.instance_id, None)
                elif event.type == pygame.JOYBUTTONDOWN and event.instance_id in devices:
                    name = devices[event.instance_id].get_name()
                    LOG.info("Controle %s, botão %d", name, event.button)
                    camera = bindings.get((name, event.button))
                    if camera:
                        trigger(camera)
    finally:
        pygame.quit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("gravador.json"))
    parser.add_argument("--listar-botoes", action="store_true", help="Mostra controles e botões USB")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.listar_botoes:
        try:
            arcade([], lambda key: None, threading.Event())
        except KeyboardInterrupt:
            pass
        return
    cfg = json.loads(args.config.read_text(encoding="utf-8"))
    base = args.config.resolve().parent
    ffmpeg = cfg.get("ffmpeg", "ffmpeg")
    if Path(ffmpeg).name != ffmpeg or (base / ffmpeg).is_file():
        ffmpeg = str(base / ffmpeg)
    if subprocess.run([ffmpeg, "-version"], stdout=subprocess.DEVNULL, env=ffmpeg_environment()).returncode:
        raise RuntimeError("FFmpeg indisponível")
    spool = base / cfg.get("spool", "fila")
    endpoint = urlsplit(cfg["upload_url"])
    if endpoint.scheme != "https" and not (
            endpoint.scheme == "http" and endpoint.hostname in ("localhost", "127.0.0.1", "::1")):
        raise ValueError("Use HTTPS no upload. HTTP está disponível para teste local.")
    logo = base / cfg["logo"] if cfg.get("logo") else None
    if logo and not logo.is_file():
        raise ValueError("Arquivo de logo não encontrado")
    if not cfg["cameras"] or any(not IDENTIFIER.fullmatch(key) for key in cfg["cameras"]):
        raise ValueError("Informe câmeras com IDs válidos")
    if any(item["camera"] not in cfg["cameras"] for item in cfg.get("arcade", [])):
        raise ValueError("Um botão USB está associado a uma câmera desconhecida")
    cameras = {key: Camera(key, item, ffmpeg) for key, item in cfg["cameras"].items()}
    opener = build_opener(NoRedirect())
    stop = threading.Event()
    pending = set()
    lock = threading.Lock()
    pool = ThreadPoolExecutor(max_workers=2)

    def save(camera, frames, clip_id):
        try:
            encode(camera, frames, spool / camera.key, clip_id, logo)
        except Exception:
            LOG.exception("%s: falha ao gerar clipe", camera.key)
        finally:
            with lock:
                pending.discard(camera.key)

    def trigger(key):
        if not key or stop.is_set():
            return
        camera = cameras.get(key)
        if camera is None:
            LOG.warning("ID de câmera desconhecido")
            return
        with lock:
            if key in pending:
                LOG.warning("%s: aguarde a codificação do clipe anterior", key)
                return
            frames = camera.snapshot()
            if frames is None:
                LOG.warning("%s: aguardando 10 segundos de vídeo contínuo", key)
                return
            stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
            pending.add(key)
            pool.submit(save, camera, frames, f"{stamp}-{uuid4().hex}.mp4")

    def start(function, *values):
        thread = threading.Thread(target=function, args=values, daemon=True)
        thread.start()
        return thread

    capture_threads = [start(camera.capture, stop) for camera in cameras.values()]
    start(upload_loop, spool, cfg["upload_url"], cfg["upload_token"], stop, opener)
    start(console, trigger)
    LOG.info("Gravador iniciado. Digite o ID da câmera e pressione Enter para salvar.")
    try:
        if cfg.get("arcade"):
            arcade(cfg["arcade"], trigger, stop)
        else:
            stop.wait()
    except KeyboardInterrupt:
        pass
    finally:
        with lock:
            stop.set()
        pool.shutdown()
        for thread in capture_threads:
            thread.join(timeout=6)


if __name__ == "__main__":
    main()
