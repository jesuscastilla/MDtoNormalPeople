# -*- coding: utf-8 -*-
"""
MD a PDF — Convierte cualquier documento Markdown en un PDF A4 vertical.

Características:
  * Interfaz gráfica (Tkinter) y línea de comandos.
  * Tipografía cuidada pensada para imprimir y leer ("para gente normal").
  * Usa Chrome, Edge o Brave en modo headless como motor de impresión, así que
    no necesita pandoc, wkhtmltopdf ni librerías PDF de Python.
  * Soporta tablas, bloques de código, notas al pie, listas de tareas,
    texto tachado, índice [TOC], imágenes locales y front matter YAML.

Uso:
  python md_a_pdf.py                 # abre la interfaz gráfica
  python md_a_pdf.py documento.md    # crea documento.pdf junto al original
  python md_a_pdf.py documento.md -o salida.pdf --abrir
"""

from __future__ import annotations

import argparse
import base64
import functools
import html
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import uuid
import zlib
from pathlib import Path

try:
    import markdown as _md
except ImportError:
    _md = None

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    import ctypes
    TK_DISPONIBLE = True
except Exception:
    TK_DISPONIBLE = False
    tk = None  # type: ignore

APP_NOMBRE = "MD a PDF"
VERSION = "1.0.0"

# Cuando el programa corre sin consola (exe con --windowed o pythonw), los
# streams no existen. Se detecta antes de redirigirlos y se sustituyen por un
# sumidero para que argparse o print nunca fallen.
_MODO_SIN_CONSOLA = (
    getattr(sys, "__stdout__", None) is None
    or (sys.stdout is None and bool(getattr(sys, "frozen", False)))
)
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w", encoding="utf-8")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w", encoding="utf-8")

# ------------------------------------------------------------- excepciones

class ErrorUsuario(Exception):
    """Error con mensaje pensado para el usuario final (sin traceback técnico)."""

class ArchivoInexistente(ErrorUsuario):
    pass

class DocumentoVacio(ErrorUsuario):
    pass

class NavegadorNoEncontrado(ErrorUsuario):
    pass

class ErrorConversion(ErrorUsuario):
    pass

# ------------------------------------------------- icono (PNG puro, sin PIL)

def _generar_png_icono() -> bytes:
    """Dibuja un icono de documento y devuelve un PNG de 64x64."""
    ancho = alto = 64
    px = bytearray(ancho * alto * 4)

    def poner(x: int, y: int, r: int, g: int, b: int, a: int = 255) -> None:
        if 0 <= x < ancho and 0 <= y < alto:
            i = (y * ancho + x) * 4
            px[i:i + 4] = bytes((r, g, b, a))

    azul = (37, 99, 235)      # cuadrado de fondo
    pagina = (255, 255, 255)  # hoja de papel
    doblez = (191, 219, 254)  # esquina doblada
    linea = (148, 163, 184)   # líneas de texto

    radio = 14
    for y in range(alto):
        for x in range(ancho):
            dx = max(radio - x, x - (ancho - 1 - radio), 0)
            dy = max(radio - y, y - (alto - 1 - radio), 0)
            if dx * dx + dy * dy <= radio * radio:
                poner(x, y, *azul)

    for y in range(14, 51):           # hoja con esquina recortada
        borde_derecho = 46 if y >= 26 else 34 + (y - 14)
        for x in range(18, borde_derecho + 1):
            poner(x, y, *pagina)
    for y in range(14, 26):           # triángulo del doblez
        for x in range(34 + (y - 14), 47):
            poner(x, y, *doblez)
    for y, x1, x2 in ((32, 24, 40), (37, 24, 36), (42, 24, 40)):
        for x in range(x1, x2 + 1):
            poner(x, y, *linea)
            poner(x, y + 1, *linea)

    def _trozo(tipo: bytes, datos: bytes) -> bytes:
        return (struct.pack(">I", len(datos)) + tipo + datos
                + struct.pack(">I", zlib.crc32(tipo + datos) & 0xFFFFFFFF))

    filas = b"".join(
        b"\x00" + bytes(px[y * ancho * 4:(y + 1) * ancho * 4])
        for y in range(alto)
    )
    png = b"\x89PNG\r\n\x1a\n"
    png += _trozo(b"IHDR", struct.pack(">IIBBBBB", ancho, alto, 8, 6, 0, 0, 0))
    png += _trozo(b"IDAT", zlib.compress(filas, 9))
    png += _trozo(b"IEND", b"")
    return png

_PNG_ICONO = _generar_png_icono()
_PNG_ICONO_B64 = base64.b64encode(_PNG_ICONO).decode("ascii")


# ----------------------------------------------------------- lectura y GFM

def leer_texto(ruta: Path) -> str:
    """Lee un archivo de texto con la codificación adecuada."""
    datos = ruta.read_bytes()
    if datos.startswith(b"\xff\xfe") or datos.startswith(b"\xfe\xff"):
        return datos.decode("utf-16")
    for codificacion in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return datos.decode(codificacion)
        except UnicodeDecodeError:
            continue
    return datos.decode("utf-8", errors="replace")  # inalcanzable; por seguridad

_RE_FRONT_MATTER = re.compile(
    r"^---[ \t]*\r?\n(.*?)\r?\n(?:---|\.\.\.)[ \t]*(?:\r?\n|$)", re.S
)
_RE_TITULO_FM = re.compile(r"^title\s*:\s*(.*?)\s*$", re.I | re.M)

def separar_front_matter(texto: str) -> tuple:
    """Devuelve (metadatos, cuerpo) quitando el front matter YAML inicial."""
    meta: dict = {}
    cuerpo = texto
    if texto.startswith("---"):
        coincidencia = _RE_FRONT_MATTER.match(texto)
        if coincidencia:
            cuerpo = texto[coincidencia.end():]
            mt = _RE_TITULO_FM.search(coincidencia.group(1))
            if mt:
                titulo = mt.group(1).strip()
                if len(titulo) >= 2 and titulo[0] in "\"'" and titulo[-1] == titulo[0]:
                    titulo = titulo[1:-1]
                meta["title"] = titulo
    return meta, cuerpo.lstrip("\r\n")

# Listas de tareas de GitHub y tachado ~~texto~~ como extensiones propias.
try:
    from markdown.extensions import Extension
    from markdown.preprocessors import Preprocessor
    from markdown.inlinepatterns import SimpleTagInlineProcessor
except ImportError:  # compatibilidad con versiones antiguas
    from markdown.inlinepatterns import SimpleTagPattern as SimpleTagInlineProcessor

class _PreprocesadorTareas(Preprocessor):
    """Convierte - [ ] y - [x] en viñetas ☐ y ☑ (fuera del código)."""
    _RE = re.compile(r"^(\s*(?:[-*+]|\d+\.)\s+)\[([ xX])\](?:\s+(.*))?$")

    def run(self, lines):
        salida = []
        dentro_codigo = False
        for linea in lines:
            if re.match(r"^\s{0,3}(```+|~~~+)", linea):
                dentro_codigo = not dentro_codigo
                salida.append(linea)
                continue
            if not dentro_codigo:
                m = self._RE.match(linea)
                if m:
                    marca = "\u2611" if m.group(2).lower() == "x" else "\u2610"
                    salida.append(f"{m.group(1)}{marca} {m.group(3) or ''}".rstrip())
                    continue
            salida.append(linea)
        return salida

class _ExtensionGFM(Extension):
    """Tareas y tachado al estilo GitHub."""
    def extendMarkdown(self, md):
        md.preprocessors.register(_PreprocesadorTareas(md), "gfm_tareas", 100)
        md.inlinePatterns.register(
            SimpleTagInlineProcessor(r"(~~)(.+?)~~", "del"), "gfm_tachado", 175
        )

def convertir_markdown(cuerpo: str) -> str:
    """Convierte el cuerpo Markdown en un fragmento HTML."""
    if _md is None:
        raise ErrorUsuario(
            "Falta la librería Markdown. Instálala con: python -m pip install markdown"
        )
    md = _md.Markdown(
        extensions=["extra", "sane_lists", "smarty", "toc", "md_in_html",
                    _ExtensionGFM()],
        extension_configs={"toc": {"title": "Índice", "toc_depth": "2-3"}},
    )
    fragmento = md.convert(cuerpo)
    # Quita la viñeta de los elementos de tarea para que solo quede ☐ / ☑.
    return re.sub(r"<li>\s*([\u2610\u2611])", r'<li class="tarea">\1', fragmento)

_RE_H1 = re.compile(r"<h1[^>]*>(.*?)</h1>", re.S | re.I)

def extraer_primer_h1(fragmento: str) -> str:
    """Extrae el texto del primer encabezado H1 del HTML."""
    m = _RE_H1.search(fragmento)
    if not m:
        return ""
    texto = re.sub(r"<[^>]+>", "", m.group(1))
    return html.unescape(texto).strip()


# ------------------------------------------------------------------- plantilla

CSS_PDF = """
@page {
  size: A4 portrait;
  margin: 20mm 18mm 22mm 18mm;
}
html {
  -webkit-print-color-adjust: exact;
  print-color-adjust: exact;
}
body {
  font-family: Georgia, "Times New Roman", serif;
  font-size: 11pt;
  line-height: 1.62;
  color: #232833;
  margin: 0;
  overflow-wrap: break-word;
}
h1, h2, h3, h4, h5, h6 {
  font-family: "Segoe UI", "Segoe UI Semibold", Arial, sans-serif;
  color: #14213d;
  line-height: 1.25;
  margin: 0.9em 0 0.4em;
  break-after: avoid-page;
  page-break-after: avoid;
}
h1 {
  font-size: 22pt;
  margin-top: 0;
  padding-bottom: 0.2em;
  border-bottom: 2px solid #f0a500;
}
h2 { font-size: 15pt; margin-top: 1.4em; }
h3 { font-size: 12.5pt; }
h4 { font-size: 11.5pt; }
h5, h6 { font-size: 11pt; font-style: italic; }
p { margin: 0.5em 0; orphans: 3; widows: 3; }
a { color: #0b57d0; text-decoration: underline; }
strong { color: #14213d; }
hr { border: 0; border-top: 1px solid #d8dbe2; margin: 1.3em 0; }
ul, ol { margin: 0.5em 0; padding-left: 1.5em; }
li { margin: 0.18em 0; }
li > ul, li > ol { margin: 0.1em 0; }
li.tarea { list-style: none; margin-left: -1.35em; }
blockquote {
  margin: 1em 0;
  padding: 0.45em 1em;
  border-left: 4px solid #f0a500;
  background: #faf7ef;
  color: #4a4f5a;
  break-inside: avoid;
  page-break-inside: avoid;
}
blockquote p:first-child { margin-top: 0; }
blockquote p:last-child { margin-bottom: 0; }
code {
  font-family: Consolas, "Cascadia Mono", "Courier New", monospace;
  font-size: 9.5pt;
  background: #f1f3f6;
  border: 1px solid #e2e5ea;
  border-radius: 3px;
  padding: 0 3px;
}
pre {
  background: #f8f9fb;
  border: 1px solid #dfe3e8;
  border-radius: 5px;
  padding: 10px 12px;
  margin: 1em 0;
  font-size: 9pt;
  line-height: 1.5;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
pre code { background: none; border: none; padding: 0; font-size: inherit; }
table {
  width: 100%;
  border-collapse: collapse;
  margin: 1em 0;
  font-size: 10pt;
}
thead { display: table-header-group; }
tr { break-inside: avoid; page-break-inside: avoid; }
th, td {
  border: 1px solid #c9ced6;
  padding: 5px 8px;
  text-align: left;
  vertical-align: top;
}
th {
  background: #f1f3f6;
  font-family: "Segoe UI", Arial, sans-serif;
  font-weight: 600;
  color: #14213d;
}
img {
  max-width: 100%;
  height: auto;
  break-inside: avoid;
  page-break-inside: avoid;
}
p > img:only-child { display: block; margin: 0.9em auto; }
.footnote { font-size: 9pt; color: #4a4f5a; }
sup { line-height: 0; }
.toc {
  background: #f8f9fb;
  border: 1px solid #dfe3e8;
  border-radius: 5px;
  padding: 0.8em 1.2em;
  margin: 1.2em 0;
  break-inside: avoid;
  page-break-inside: avoid;
}
.toc > span {
  font-family: "Segoe UI", Arial, sans-serif;
  font-weight: 600;
  color: #14213d;
}
.toc ul { list-style: none; padding-left: 0.2em; margin: 0.4em 0 0; }
.toc ul ul { padding-left: 1.2em; }
.toc a { text-decoration: none; color: #14213d; }
""".strip()

PLANTILLA_HTML = """<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="script-src 'none'; object-src 'none'">
<base href="@BASE@">
<title>@TITULO@</title>
<style>
""" + CSS_PDF + """
</style>
</head>
<body>
@CUERPO@
</body>
</html>
"""

def construir_html(cuerpo_html: str, titulo: str, base_uri: str) -> str:
    """Ensambla el documento HTML completo listo para imprimir."""
    return (PLANTILLA_HTML
            .replace("@BASE@", html.escape(base_uri, quote=True))
            .replace("@TITULO@", html.escape(titulo or "", quote=True))
            .replace("@CUERPO@", cuerpo_html))


# ------------------------------------------------------------- navegador y PDF

@functools.lru_cache(maxsize=1)
def buscar_navegador() -> Path:
    """Localiza Chrome, Edge, Brave o Chromium instalado."""
    candidatos: list = []
    variable = os.environ.get("MD2PDF_BROWSER", "").strip().strip('"')
    if variable:
        candidatos.append(Path(variable))
    raices = [Path(p) for p in (
        os.environ.get("ProgramFiles", ""),
        os.environ.get("ProgramFiles(x86)", ""),
        os.environ.get("LOCALAPPDATA", ""),
    ) if p]
    for raiz in raices:
        candidatos += [
            raiz / "Google" / "Chrome" / "Application" / "chrome.exe",
            raiz / "Microsoft" / "Edge" / "Application" / "msedge.exe",
            raiz / "BraveSoftware" / "Brave-Browser" / "Application" / "brave.exe",
            raiz / "Chromium" / "Application" / "chrome.exe",
        ]
    if sys.platform == "win32":
        try:
            import winreg
        except ImportError:
            winreg = None
        if winreg is not None:
            for nombre in ("chrome.exe", "msedge.exe", "brave.exe"):
                subclave = (r"SOFTWARE\Microsoft\Windows\CurrentVersion"
                            r"\App Paths" + "\\" + nombre)
                for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                    for vista in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
                        try:
                            with winreg.OpenKey(hive, subclave, 0,
                                                winreg.KEY_READ | vista) as clave:
                                valor, _ = winreg.QueryValueEx(clave, None)
                                if valor:
                                    candidatos.append(Path(valor))
                        except OSError:
                            pass
    for ejecutable in ("chrome", "msedge", "brave", "chromium"):
        encontrado = shutil.which(ejecutable)
        if encontrado:
            candidatos.append(Path(encontrado))
    for candidato in candidatos:
        try:
            if candidato.is_file():
                return candidato
        except OSError:
            continue
    raise NavegadorNoEncontrado(
        "No se encontró Chrome, Edge ni Brave. Instala uno de estos navegadores "
        "o indica la ruta del ejecutable en la variable de entorno MD2PDF_BROWSER."
    )


def _es_elevado() -> bool:
    """True si el proceso actual tiene privilegios de administrador (Windows)."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False

def _comando_powershell_lanzar(navegador: Path, banderas) -> list:
    """Comando PowerShell que lanza el navegador con ShellExecute (Start-Process).

    Desde un proceso elevado, Chrome se relanza a sí mismo sin elevación y el
    proceso original termina al instante sin imprimir; Start-Process evita ese
    problema porque usa ShellExecute.
    """
    def _citar(texto: str) -> str:
        return "'" + texto.replace("'", "''") + "'"

    argumentos = ", ".join(_citar(a) for a in banderas)
    return [
        "powershell", "-NoProfile", "-NonInteractive", "-Command",
        f"Start-Process -FilePath {_citar(str(navegador))} "
        f"-ArgumentList {argumentos} -Wait",
    ]

def _imprimir_con_navegador(navegador: Path, doc_html: str, ruta_pdf: Path) -> Path:
    """Genera el PDF llamando al navegador en modo headless y lo coloca en destino."""
    carpeta_temp = Path(tempfile.mkdtemp(prefix="md_a_pdf_"))
    pdf_temporal = ruta_pdf.parent / f".{ruta_pdf.stem}.{uuid.uuid4().hex[:8]}.pdf"
    try:
        html_tmp = carpeta_temp / "documento.html"
        html_tmp.write_text(doc_html, encoding="utf-8")
        banderas = [
            "--headless=new",
            "--disable-gpu",
            "--no-pdf-header-footer",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--disable-background-networking",
            "--disable-sync",
            "--mute-audio",
            "--hide-scrollbars",
            "--disable-breakpad",
            "--metrics-recording-only",
            "--allow-file-access-from-files",
            f"--user-data-dir={carpeta_temp / 'perfil'}",
            "--virtual-time-budget=8000",
            f"--print-to-pdf={pdf_temporal}",
            html_tmp.resolve().as_uri(),
        ]
        salida_diagnostico = ""
        if _es_elevado():
            # Desde un proceso elevado, Chrome se relanza sin elevación y el
            # proceso original termina al instante sin imprimir. Se lanza con
            # ShellExecute (Start-Process) y se espera al PDF resultante.
            subprocess.run(_comando_powershell_lanzar(navegador, banderas),
                           capture_output=True, timeout=150)
            for _ in range(300):
                if pdf_temporal.exists() and pdf_temporal.stat().st_size > 0:
                    break
                time.sleep(0.1)
        else:
            opciones = {"capture_output": True, "timeout": 120}
            if os.name == "nt":
                opciones["creationflags"] = subprocess.CREATE_NO_WINDOW
            try:
                proceso = subprocess.run([str(navegador)] + banderas, **opciones)
            except subprocess.TimeoutExpired:
                raise ErrorConversion(
                    "El navegador tardó demasiado en generar el PDF. "
                    "Cierra otras ventanas del navegador y vuelve a intentarlo."
                )
            for _ in range(50):
                if pdf_temporal.exists() and pdf_temporal.stat().st_size > 0:
                    break
                time.sleep(0.1)
            salida_diagnostico = ((proceso.stderr or proceso.stdout or b"")
                                  .decode("utf-8", errors="replace").strip())
        if not pdf_temporal.exists() or pdf_temporal.stat().st_size == 0:
            detalle = (f"\n\nDetalle del navegador:\n{salida_diagnostico[-600:]}"
                       if salida_diagnostico else "")
            pista = ""
            if _es_elevado():
                pista = ("\n\nConsejo: Chrome a veces no genera el PDF cuando el "
                         "programa se ejecuta como administrador. Prueba a "
                         "ejecutarlo sin elevación.")
            raise ErrorConversion(f"El navegador no generó el PDF.{detalle}{pista}")
        if not pdf_temporal.read_bytes().startswith(b"%PDF"):
            raise ErrorConversion("El archivo generado no es un PDF válido.")
        try:
            os.replace(pdf_temporal, ruta_pdf)
        except OSError as exc:
            raise ErrorConversion(
                f"No se pudo escribir «{ruta_pdf}». Comprueba que no esté abierto "
                f"en otro programa y que la carpeta permita escritura. ({exc})"
            )
    finally:
        shutil.rmtree(carpeta_temp, ignore_errors=True)
        try:
            pdf_temporal.unlink(missing_ok=True)
        except OSError:
            pass
    return ruta_pdf

def convertir_a_pdf(ruta_md, ruta_pdf=None, abrir=False) -> Path:
    """Convierte un documento Markdown en un PDF A4. Devuelve la ruta del PDF."""
    ruta_md = Path(ruta_md).expanduser()
    if not ruta_md.is_file():
        raise ArchivoInexistente(f"No existe el archivo: {ruta_md}")
    texto = leer_texto(ruta_md)
    meta, cuerpo = separar_front_matter(texto)
    if not cuerpo.strip():
        raise DocumentoVacio(f"El documento no contiene texto: {ruta_md}")
    fragmento_html = convertir_markdown(cuerpo)
    titulo = meta.get("title") or extraer_primer_h1(fragmento_html) or ruta_md.stem
    base_uri = ruta_md.resolve().parent.as_uri() + "/"
    documento = construir_html(fragmento_html, titulo, base_uri)

    if ruta_pdf is None:
        ruta_pdf = ruta_md.with_suffix(".pdf")
    ruta_pdf = Path(ruta_pdf).expanduser()
    if not ruta_pdf.suffix:
        ruta_pdf = ruta_pdf.with_suffix(".pdf")
    if ruta_pdf.resolve() == ruta_md.resolve():
        raise ErrorConversion("El PDF de salida no puede ser el propio documento Markdown.")
    ruta_pdf.parent.mkdir(parents=True, exist_ok=True)

    navegador = buscar_navegador()
    resultado = _imprimir_con_navegador(navegador, documento, ruta_pdf)
    if abrir and hasattr(os, "startfile"):
        try:
            os.startfile(resultado)
        except OSError:
            pass
    return resultado


# ------------------------------------------------------------------- consola

def _imprimir(mensaje: str) -> None:
    try:
        print(mensaje)
    except Exception:
        pass

def _modo_ventana() -> bool:
    """True cuando el programa corre sin consola (exe --windowed o pythonw)."""
    return _MODO_SIN_CONSOLA and TK_DISPONIBLE

def _mostrar_error_gui(mensaje: str) -> None:
    if not TK_DISPONIBLE:
        return
    try:
        raiz = tk._default_root
        if raiz is None:
            raiz = tk.Tk()
            raiz.withdraw()
        messagebox.showerror(APP_NOMBRE, mensaje, parent=raiz)
    except Exception:
        pass

def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    analizador = argparse.ArgumentParser(
        prog="md_a_pdf",
        description="Convierte documentos Markdown en PDF A4 vertical, "
                    "limpios y listos para leer.",
    )
    analizador.add_argument(
        "archivos", nargs="*",
        help="Documentos .md a convertir. Sin argumentos se abre la interfaz gráfica.")
    analizador.add_argument(
        "-o", "--salida",
        help="Ruta del PDF resultante (solo con un único documento).")
    analizador.add_argument(
        "--abrir", action="store_true",
        help="Abrir cada PDF generado al terminar.")
    analizador.add_argument(
        "--gui", action="store_true",
        help="Abrir la interfaz gráfica aunque se indiquen archivos.")
    analizador.add_argument(
        "--version", action="version", version=f"{APP_NOMBRE} {VERSION}")
    args = analizador.parse_args(argv)

    if args.gui or not args.archivos:
        if not TK_DISPONIBLE:
            raise SystemExit("Tkinter no está disponible; usa la línea de comandos.")
        return _lanzar_gui()
    if args.salida and len(args.archivos) > 1:
        raise SystemExit("La opción --salida solo puede usarse con un único documento.")

    errores = 0
    for indice, archivo in enumerate(args.archivos):
        salida = Path(args.salida) if (args.salida and indice == 0) else None
        try:
            pdf = convertir_a_pdf(archivo, salida, abrir=args.abrir)
            _imprimir(f"✓ {archivo} → {pdf}")
        except ErrorUsuario as exc:
            errores += 1
            _imprimir(f"✗ {archivo}: {exc}")
            if _modo_ventana():
                _mostrar_error_gui(f"{archivo}\n\n{exc}")
    return 1 if errores else 0

def _excepthook(tipo, valor, tb):
    import traceback
    mensaje = "".join(traceback.format_exception(tipo, valor, tb))
    _imprimir(mensaje)
    if _modo_ventana():
        _mostrar_error_gui(f"Error inesperado:\n\n{mensaje[-1200:]}")

sys.excepthook = _excepthook


# ---------------------------------------------------------------------- GUI

class Aplicacion:
    """Interfaz gráfica sencilla para la conversión."""

    def __init__(self, raiz):
        self.raiz = raiz
        self.cola = queue.Queue()
        self.convirtiendo = False

        raiz.title(f"{APP_NOMBRE} — Markdown a PDF A4")
        raiz.minsize(620, 300)
        raiz.resizable(True, False)

        self.var_entrada = tk.StringVar()
        self.var_salida = tk.StringVar()
        self.var_abrir = tk.BooleanVar(value=True)
        self.var_estado = tk.StringVar(
            value="Elige un documento Markdown y pulsa «Convertir a PDF A4»."
        )

        try:
            self._foto = tk.PhotoImage(data=_PNG_ICONO_B64)
            raiz.iconphoto(True, self._foto)
        except Exception:
            self._foto = None

        estilo = ttk.Style(raiz)
        estilo.configure("Acento.TButton", padding=(10, 7),
                         font=("Segoe UI", 10, "bold"))

        marco = ttk.Frame(raiz, padding=(18, 14))
        marco.pack(fill="both", expand=True)
        marco.columnconfigure(1, weight=1)

        tk.Label(marco, text="Markdown → PDF A4", font=("Segoe UI", 16, "bold"),
                 fg="#14213d").grid(row=0, column=0, columnspan=3, sticky="w")
        tk.Label(marco, text="Convierte cualquier documento Markdown en un PDF A4 vertical, limpio y agradable de leer.",
                 fg="#5a6072", wraplength=560, justify="left"
                 ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(0, 10))

        ttk.Label(marco, text="Documento Markdown:").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Entry(marco, textvariable=self.var_entrada).grid(
            row=2, column=1, sticky="ew", padx=(8, 8), pady=4)
        ttk.Button(marco, text="Elegir…", command=self._elegir_entrada).grid(
            row=2, column=2, pady=4)

        ttk.Label(marco, text="Guardar PDF como:").grid(row=3, column=0, sticky="w", pady=4)
        ttk.Entry(marco, textvariable=self.var_salida).grid(
            row=3, column=1, sticky="ew", padx=(8, 8), pady=4)
        ttk.Button(marco, text="Elegir…", command=self._elegir_salida).grid(
            row=3, column=2, pady=4)

        ttk.Checkbutton(marco, text="Abrir el PDF al terminar",
                        variable=self.var_abrir).grid(
            row=4, column=1, sticky="w", pady=(8, 4))

        self.boton = ttk.Button(marco, text="Convertir a PDF A4",
                                command=self._convertir, style="Acento.TButton")
        self.boton.grid(row=5, column=1, sticky="ew", padx=(8, 8), pady=(6, 8))

        ttk.Label(marco, textvariable=self.var_estado, foreground="#5a6072",
                  wraplength=560, justify="center"
                  ).grid(row=6, column=0, columnspan=3, sticky="we")

        self._entradas = [marco.grid_slaves(row=fila, column=1)[0] for fila in (2, 3)]
        for entrada in self._entradas:
            entrada.bind("<Return>", lambda _evento: self._convertir())

        raiz.after(120, self._revisar_cola)

    # ------------------------------------------------------------------ eventos

    def _elegir_entrada(self):
        ruta = filedialog.askopenfilename(
            parent=self.raiz, title="Elige un documento Markdown",
            filetypes=[("Markdown", "*.md *.markdown *.mdown *.mkd *.txt"),
                       ("Todos los archivos", "*.*")],
        )
        if ruta:
            self.var_entrada.set(ruta)
            if not self.var_salida.get():
                self.var_salida.set(str(Path(ruta).with_suffix(".pdf")))

    def _elegir_salida(self):
        origen = Path(self.var_entrada.get()) if self.var_entrada.get() else None
        ruta = filedialog.asksaveasfilename(
            parent=self.raiz, title="Guardar PDF como",
            defaultextension=".pdf", filetypes=[("PDF", "*.pdf")],
            initialdir=str(origen.parent) if origen else None,
            initialfile=(origen.stem + ".pdf") if origen else None,
        )
        if ruta:
            self.var_salida.set(ruta)


    def _convertir(self):
        if self.convirtiendo:
            return
        entrada = self.var_entrada.get().strip().strip('"')
        salida = self.var_salida.get().strip().strip('"')
        if not entrada:
            messagebox.showwarning(APP_NOMBRE, "Elige primero un documento Markdown.")
            return
        if not Path(entrada).is_file():
            messagebox.showerror(APP_NOMBRE, f"No existe el archivo:\n{entrada}")
            return
        if not salida:
            salida = str(Path(entrada).with_suffix(".pdf"))
            self.var_salida.set(salida)
        destino = Path(salida)
        if destino.exists() and not messagebox.askyesno(
            APP_NOMBRE,
            f"El archivo ya existe:\n{destino}\n\n¿Quieres sobrescribirlo?",
        ):
            return
        self.convirtiendo = True
        self.boton.configure(state="disabled")
        self.raiz.configure(cursor="wait")
        self.var_estado.set("Convirtiendo… suele tardar unos segundos.")
        threading.Thread(
            target=self._trabajo, args=(entrada, salida, self.var_abrir.get()),
            daemon=True,
        ).start()

    def _trabajo(self, entrada, salida, abrir):
        try:
            pdf = convertir_a_pdf(entrada, salida, abrir=False)
            self.cola.put(("ok", str(pdf), abrir))
        except ErrorUsuario as exc:
            self.cola.put(("error", str(exc)))
        except Exception:
            import traceback
            self.cola.put(("error", f"Error inesperado:\n{traceback.format_exc()[-1200:]}"))

    def _revisar_cola(self):
        try:
            while True:
                tipo, *datos = self.cola.get_nowait()
                if tipo == "ok":
                    ruta_pdf = datos[0]
                    self.var_estado.set(f"PDF creado: {Path(ruta_pdf).name}")
                    if datos[1]:
                        try:
                            os.startfile(ruta_pdf)
                        except OSError:
                            pass
                else:
                    self.var_estado.set("Error al convertir.")
                    messagebox.showerror(APP_NOMBRE, datos[0], parent=self.raiz)
        except queue.Empty:
            pass
        finally:
            if self.convirtiendo and self.cola.empty():
                self.convirtiendo = False
                self.boton.configure(state="normal")
                self.raiz.configure(cursor="")
        self.raiz.after(120, self._revisar_cola)

def _lanzar_gui() -> int:
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
    raiz = tk.Tk()
    Aplicacion(raiz)
    raiz.mainloop()
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except ErrorUsuario as exc:
        _imprimir(f"Error: {exc}")
        if _modo_ventana():
            _mostrar_error_gui(str(exc))
        raise SystemExit(1)
