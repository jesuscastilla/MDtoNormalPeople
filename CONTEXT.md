# CONTEXT.md — MDtoNormalPeople

> Contexto local del proyecto. **Fuera del ámbito de `G:\GITHUB`**; este
> archivo no se mezcla con `G:\GITHUB\CONTEXT.md`.

## Estado

- Fecha inicial: 15-11-2026
- Estado: funcional y validado (v1.0.0), con .exe en `dist/`.

## Arquitectura

Flujo de conversión:

1. Lectura del `.md` (UTF-8/UTF-16/CP1252) y limpieza de front matter YAML.
2. Markdown → HTML con python-markdown (`extra`, `sane_lists`, `smarty`, `toc`,
   `md_in_html`) más extensiones propias (tareas `- [ ]`, tachado `~~x~~`).
3. Plantilla HTML + CSS de impresión (`@page { size: A4 portrait }`).
4. Chrome/Edge/Brave headless (`--print-to-pdf`, perfil temporal; los scripts
   del documento se bloquean vía CSP) genera un PDF temporal.
5. Verificación (`%PDF`, archivo no vacío) y reemplazo atómico en destino.

## Dependencias

- Python 3.15 (runtime), Tkinter, `Markdown>=3.5`.
- Chrome/Edge/Brave (motor de impresión headless).
- PyInstaller (solo para construir `dist\MD a PDF.exe`).

## API interna (`md_a_pdf.py`)

- `leer_texto`, `separar_front_matter`, `convertir_markdown`, `construir_html`
- `buscar_navegador`, `_imprimir_con_navegador`
- `convertir_a_pdf(ruta_md, ruta_pdf=None, abrir=False) -> Path`
- `main(argv)`, GUI en la clase `Aplicacion`
- Icono PNG generado por código (`_generar_png_icono`) y envuelto en ICO por
  `herramientas\crear_icono.py`.

## Configuración

- Variable de entorno `MD2PDF_BROWSER` → ruta del ejecutable del navegador.
- Flags headless: `--headless=new`, `--no-pdf-header-footer`, `--disable-gpu`,
  `--allow-file-access-from-files`, `--virtual-time-budget=8000`,
  `--user-data-dir` temporal. En procesos elevados se lanza con `Start-Process`
  (ShellExecute) porque Chrome se relanza sin elevación; `--blink-settings`
  rompe ese relanzamiento y no se usa.

## Comandos

- GUI: `python md_a_pdf.py` o doble clic en `MD a PDF.bat`.
- CLI: `python md_a_pdf.py doc.md [-o salida.pdf] [--abrir] [--gui]`.
- Build: `python -m pip install pyinstaller`, `python herramientas\crear_icono.py`
  y `python -m PyInstaller --noconfirm --clean --onefile --windowed --name "MD a PDF" --icon icono.ico md_a_pdf.py`.

## Decisiones

- A4 vertical, márgenes 20/18/22 mm; tipografía Georgia / Segoe UI / Consolas.
- Sin números de página ni encabezados (limitación de Chrome CLI; añadible vía
  DevTools Protocol si se necesita).
- Sobrescritura: la GUI pregunta; la CLI sobrescribe.
- Detección de navegador: `MD2PDF_BROWSER` → rutas estándar → Registro → PATH.

## [15-11-2026] — Validación completa y compilación del .exe

- **Tipo:** Configuración
- **Cambio:** construido `dist\MD a PDF.exe` (PyInstaller 6.22.3, onefile
  windowed, 13,8 MB, icono propio). Validado de punta a punta: PDF A4 vertical
  (594.96×841.92 pt), 3 páginas, título en metadatos, índice, tablas, código,
  imagen SVG, notas al pie, rutas con ñ/espacios, CP1252, varios archivos,
  `.bat` (arrastrar y soltar) y GUI del exe.
- **Impacto:** todo el proyecto `G:\MDtoNormalPeople`.

## [15-11-2026] — Creación inicial del proyecto (v1.0.0 + .exe)

- **Tipo:** Arquitectura / Configuración
- **Cambio:** conversor Markdown→PDF A4 con GUI Tkinter, CLI, lanzador `.bat` y
  `.exe` PyInstaller; motor de impresión Chrome headless.
- **Impacto:** todo el proyecto `G:\MDtoNormalPeople` (nuevo). No afecta a
  `G:\GITHUB`.
