# MD a PDF — de Markdown a PDF A4, para gente normal

[![Platform: Windows](https://img.shields.io/badge/Platform-Windows%2010%20%7C%2011-blue.svg?style=flat-square)]()
[![Python: 3.9+](https://img.shields.io/badge/Python-3.9+-brightgreen.svg?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![Engine: Chromium Headless](https://img.shields.io/badge/Engine-Chrome%20%7C%20Edge%20%7C%20Brave-orange.svg?style=flat-square)]()
[![No Pandoc Needed](https://img.shields.io/badge/Dependencies-Zero%20Pandoc%20%7C%20Zero%20LaTeX-success.svg?style=flat-square)]()

Convierte cualquier documento Markdown (`.md`) en un **PDF vertical A4**, con
tipografía cuidada, tablas bien maquetadas y listo para imprimir, leer o
compartir. Sin pandoc, sin librerías complicadas: usa el motor de impresión de
Chrome, Edge o Brave en modo invisible.

## Requisitos

- Windows 10 u 11.
- Chrome, Edge o Brave instalado (se usa su motor de impresión en modo headless).
- Para la versión Python: Python 3.9 o superior. El `.exe` **no** necesita Python.

## Uso

### Con el .exe (no necesita Python)

1. Doble clic en `dist\MD a PDF.exe` → se abre la ventana del conversor.
2. Elige el documento Markdown, indica dónde guardar el PDF y pulsa
   **Convertir a PDF A4**.
3. También puedes arrastrar uno o varios `.md` sobre `MD a PDF.bat` (o sobre el
   propio `.exe`): los PDF se crean junto a los originales y se abren al
   terminar.

### Con Python

```powershell
pip install -r requirements.txt

python md_a_pdf.py                          # abre la interfaz gráfica
python md_a_pdf.py documento.md             # crea documento.pdf al lado
python md_a_pdf.py documento.md -o salida.pdf --abrir
python md_a_pdf.py uno.md dos.md            # varios a la vez
```

`MD a PDF.bat` hace lo mismo: doble clic abre la interfaz; si le arrastras
archivos, los convierte directamente.

## Cómo funciona

1. Lee el Markdown (UTF-8, UTF-16 o CP1252) y retira el front matter YAML.
2. Lo convierte a HTML con tablas, código, notas al pie, tareas, tachado e
   índice `[TOC]`.
3. Le aplica una hoja de estilo de impresión A4 vertical (márgenes 20/18/22 mm,
   Georgia + Segoe UI + Consolas).
4. Chrome, Edge o Brave en modo headless (sin ventana, con un perfil temporal)
   genera el PDF.
5. El programa verifica el PDF resultante y lo coloca en su destino.

## Soporte de Markdown

Tablas, bloques de código, imágenes locales o remotas, enlaces, listas
(incluidas las de tareas `- [ ]`), citas, notas al pie, texto tachado
`~~texto~~`, listas de definiciones, índice con `[TOC]` y front matter `---`
con `title:`. El HTML incrustado también se admite.

## Limitaciones conocidas

- No añade números de página ni encabezados: Chrome en línea de comandos no
  permite plantillas personalizadas. La salida es limpia a propósito.
- No renderiza fórmulas LaTeX ni diagramas Mermaid (se muestran como código).
- Las imágenes remotas requieren conexión a internet.
- Por seguridad, cualquier script incrustado en el documento se bloquea mediante
  la política de seguridad (CSP) de la página.

## Solución de problemas

- **«No se encontró Chrome, Edge ni Brave»**: instala uno de ellos o define la
  variable de entorno `MD2PDF_BROWSER` con la ruta del ejecutable.
- **Chrome no genera el PDF si ejecutas como administrador**: en algunos
  equipos, Chrome se niega a imprimir cuando se lanza desde un programa
  elevado. Ejecuta el programa sin elevación (doble clic normal) y funcionará.
- **El PDF no se sobrescribe**: ciérralo en el visor e inténtalo de nuevo.
- **El antivirus avisa al abrir el .exe**: es un falso positivo habitual de los
  ejecutables empaquetados con PyInstaller. El código fuente está incluido y
  puedes reconstruir el .exe tú mismo (instrucciones abajo) o usar la versión
  Python.
- **Acentos extraños**: la codificación se detecta automáticamente; si un
  documento concreto falla, guárdalo como UTF-8.

## Reconstruir el .exe

```powershell
python -m pip install pyinstaller
python herramientas\crear_icono.py
python -m PyInstaller --noconfirm --clean --onefile --windowed --name "MD a PDF" --icon icono.ico md_a_pdf.py
```

El ejecutable queda en `dist\MD a PDF.exe`.

## Privacidad

Todo el proceso es local. El navegador se lanza con un perfil temporal, sin
sincronización ni extensiones, y el documento no se envía a ningún servicio.

## Archivos del proyecto

| Archivo | Función |
| --- | --- |
| `md_a_pdf.py` | Programa principal (interfaz gráfica + línea de comandos) |
| `ejemplo.md`, `ejemplo_imagen.svg` | Documento de prueba con todo el soporte |
| `MD a PDF.bat` | Lanzador para Windows (doble clic o arrastrar archivos) |
| `herramientas\crear_icono.py` | Genera `icono.ico` para el .exe |
| `dist\MD a PDF.exe` | Ejecutable listo para usar |
