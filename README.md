# ⚡ PNG-Glich-Lab — GLITCH_CORE STUDIO v2.0

Estudio web local de arte glitch destructivo con interfaz optimizada para **16:9**, motor modular de **34 efectos**, cadena reordenable, suite completa de aleatoriedad con candados y exportación en alta resolución o loops animados (`GIF` / `WebP`).

![GLITCH_CORE STUDIO v2.0 — Interfaz 16:9](assets/showcase/studio_v2_ui.jpg)

## Galería de Ejemplos

| Ondas Líquidas & Warp | CRT & Aberración Cromática |
| :---: | :---: |
| ![Ondas Líquidas](assets/showcase/sample_wave_liquid.jpg) | ![Neon CRT](assets/showcase/sample_neon_crt.jpg) |
| **Estética Analógica / CRT** | **Bloques, Desgarro & Databend** |
| ![Street CRT](assets/showcase/sample_street_crt.jpg) | ![Street Glitch](assets/showcase/sample_street_glitch.jpg) |

## Características principales (v2.0)

- **34 efectos de distorsión y transformación** en 5 categorías:
  - **Distorsión:** Pixel Sorting, Databend, Desplazar Bloques, JPEG Crush / Datamosh, Pixel Melt, Bit Crush, Eco Fantasma, Desgarro Vertical, Cizalla Horizontal.
  - **Warp & Geometría:** Ondas/Líquido, Vórtice/Espiral, Cristal Roto, Caleidoscopio, Ojo de Pez/Lente, Cortes Diagonales.
  - **Cromático:** Desfase RGB, Deriva de Tono (HSV), Posterización, Reducción de Paleta, Intercambio RGB, Bandas RGB Swap, Negativo Selectivo.
  - **Analógico & Óptico:** Scanlines, VHS Tracking, Monitor CRT Fósforo, Halación/Glow Neón, Aberración Radial RGB, Ruido Estático.
  - **Estilizado & Retro:** Dithering Retro Bayer (GameBoy, 1-Bit, CGA, Cyber), Mapa Térmico/Duotono, Contornos Neón, Pixelado 8-Bit, Mosaico Promedio, Contraste/Saturación.
- **Suite completa de aleatoriedad:** Caos Total, Mutar ±, Semilla, Mezclar Orden, Aleatorizar Fuerzas, Dado por Categoría, Explorador **4× Variantes (2×2)** y **candados granulares de 3 estados** (`🔓` / `🔒` / `🚫`).
- **Flujo de estudio 16:9:** Zoom con rueda + pan, modos `Glitch` / `Split Wipe` / `Lado a Lado` / `Original` / `4× Variantes`, tecla `Espacio` para ver el original, Historial visual con `Undo/Redo` y favoritos `⭐`, bucle `♻️ Re-Glitch Encima`, preservación de transparencia **PNG Alpha**, modos de fusión y 10 recetas listas.
- **Exportación:** `PNG` / `JPG` / `WEBP` a resolución original completa, copia al portapapeles con 1 clic y exportación de loops **GIF / WebP animados**.

## Instalación y uso

### Requisitos
Python 3.10+ y dependencias:

```bash
pip install -r requirements.txt
```

### Lanzar la interfaz web (Windows)
Haz doble clic en `run_gui.bat`, o ejecuta:

```bash
python app.py
```

Se abrirá en `http://127.0.0.1:8000`.

### Modo Dropzone / CLI
Arrastra imágenes sobre `glitch_dropzone.bat` o ejecuta desde consola:

```bash
python glitch_art.py imagen.png --preset cyberpunk_neon --intensity 85
```
