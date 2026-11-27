# -*- coding: utf-8 -*-
"""Genera icono.ico a partir del PNG embebido en md_a_pdf.py."""
import struct
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from md_a_pdf import _PNG_ICONO  # noqa: E402


def crear_ico(png: bytes) -> bytes:
    """Envuelve un PNG en un archivo .ico (formato aceptado por Windows)."""
    ancho = int.from_bytes(png[16:20], "big")
    alto = int.from_bytes(png[20:24], "big")
    cabecera = struct.pack("<HHH", 0, 1, 1)
    entrada = struct.pack("<BBBBHHII", min(ancho, 256), min(alto, 256), 0, 0, 1, 32, len(png), 22)
    return cabecera + entrada + png


if __name__ == "__main__":
    destino = RAIZ / "icono.ico"
    destino.write_bytes(crear_ico(_PNG_ICONO))
    print(f"icono.ico creado ({destino.stat().st_size} bytes)")
