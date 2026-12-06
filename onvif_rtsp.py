"""Mostra os perfis RTSP de uma câmera ONVIF com o IP informado."""
import argparse
from getpass import getpass

from onvif import ONVIFCamera


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ip")
    parser.add_argument("--port", type=int, default=80)
    parser.add_argument("--user", default="admin")
    args = parser.parse_args()
    camera = ONVIFCamera(args.ip, args.port, args.user, getpass("Senha ONVIF: "))
    media = camera.create_media_service()
    for profile in media.GetProfiles():
        result = media.GetStreamUri({
            "StreamSetup": {"Stream": "RTP-Unicast", "Transport": {"Protocol": "RTSP"}},
            "ProfileToken": profile.token,
        })
        print(f"{profile.Name}: {result.Uri}")


if __name__ == "__main__":
    main()
