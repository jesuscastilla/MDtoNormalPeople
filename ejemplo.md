---
title: "Guía de ejemplo — MD a PDF"
---

[TOC]

# Guía de ejemplo

Este documento demuestra cómo **MD a PDF** convierte cualquier Markdown en un
PDF A4 vertical, limpio y agradable de leer. No hace falta saber nada técnico:
el programa se encarga de la maquetación y del resultado.

## 1. Texto enriquecido

Puedes usar *cursiva*, **negrita**, `código en línea`, [enlaces](https://es.wikipedia.org/wiki/Markdown)
y texto ~~tachado~~. Los guiones — como este — se convierten en caracteres
tipográficos elegantes, y los enlaces quedan bien visibles en el papel.

> **Consejo:** escribe con calma. Markdown es texto plano: las almohadillas
> `##` crean secciones y los asteriscos `**` resaltan. El resto lo hace el
> conversor.

## 2. Listas

- Elemento uno
- Elemento dos
  - Subelemento anidado
  - Otro subelemento
- Elemento tres

### Tareas pendientes

- [x] Crear el conversor
- [x] Probar la salida en A4
- [ ] Compartirlo con la familia

## 3. Una tabla

| Concepto | Sencillez | Resultado |
| -------- | :-------: | --------- |
| Markdown | Alta | PDF A4 vertical |
| Word | Media | DOCX pesado |
| LaTeX | Baja | PDF muy técnico |

## 4. Código

Un bloque de código conserva el texto tal cual, con saltos de línea y sangrado:

```python
def saludar(nombre):
    print(f"¡Hola, {nombre}! Bienvenido a un PDF con buena pinta.")

saludar("gente normal")
```

Y también se puede incluir `print("código")` dentro de una frase.

## 5. Imágenes

Las imágenes que estén junto al documento se insertan solas y se ajustan al
ancho útil de la página:

![Ejemplo de conversión a PDF](ejemplo_imagen.svg)

## 6. Por qué conviene tenerlo todo en PDF

Muchas personas escriben apuntes, recetas, cartas o guías en texto plano y
luego se encuentran con que compartir o imprimir ese texto es un engorro. Un
PDF resuelve el problema de golpe: se ve igual en cualquier ordenador, en el
móvil y en el papel. Por eso este programa convierte el documento sin pedirte
que toques nada de formato.

Además, al usar una hoja de estilo pensada para imprimir, el resultado es
cómodo de leer: márgenes generosos, letra con buen tamaño, títulos bien
separados y tablas con cabecera repetida en cada página. Todo lo que se pide
es que el documento esté escrito con orden, que es algo que conviene de todas
maneras.

El formato A4 vertical es el estándar de la mayoría de los países: cartas,
informes, apuntes y recetarios caben en la misma hoja y en las mismas
carpetas. Si un documento es muy largo, el conversor reparte el contenido en
tantas páginas como hagan falta, sin cortar tablas, imágenes ni citas por la
mitad cuando es posible evitarlo.

## 7. Notas al pie

Las notas al pie también funcionan: se numeran solas y aparecen al final del
documento.[^1] Basta con escribir la referencia una sola vez.[^2]

[^1]: Esta es una nota al pie de ejemplo, generada automáticamente.
[^2]: Y esta, otra, para comprobar que la numeración es correcta.

## 8. Para terminar

Crea un documento, prueba el programa y disfruta del resultado. Si algo no te
convence, puedes editar el Markdown y volver a convertir: el proceso es
inmediato y no estropea nada del original.
