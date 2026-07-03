# Analizador de documentos no estructurados

App en Streamlit para transformar documentos `.docx` no estructurados en una base de datos SQLite y después analizarlos con técnicas de análisis textual, n-gramas, redes semánticas y grafo de conocimiento.

## Qué hace

- Sube un documento `.docx`.
- Extrae párrafos y tablas.
- Crea una base de datos con tablas normalizadas.
- Segmenta el texto.
- Normaliza términos, incluyendo singular/plural.
- Permite quitar palabras manualmente desde la interfaz.
- Filtra términos demasiado frecuentes y poco frecuentes.
- Calcula frecuencias, bigramas y trigramas.
- Genera nubes de palabras, bigramas y trigramas.
- Muestra matriz sección-término.
- Muestra distribución de sentimiento.
- Construye redes complejas de términos, bigramas y trigramas.
- Detecta comunidades semánticas.
- Calcula PageRank, grado ponderado e intermediación.
- Construye un grafo de conocimiento.
- Permite explorar evidencia textual original.
- Exporta SQLite y Excel.

## Ejecutar localmente

```bash
pip install -r requirements.txt
streamlit run app.py
```

También puedes ejecutar:

```bash
python3 app.py
```

El script intentará instalar dependencias faltantes y abrir Streamlit.

## Desplegar para compartir

La forma más directa es usar Streamlit Community Cloud:

1. Sube este repositorio a GitHub.
2. Entra a https://share.streamlit.io/
3. Selecciona el repositorio.
4. Usa:
   - Main file path: `app.py`
   - Python version: 3.11 o superior
5. Publica la app y comparte la URL.

## Archivos principales

- `app.py`: aplicación Streamlit.
- `requirements.txt`: dependencias.
- `outputs/analizador_documentos_streamlit.py`: copia de trabajo del script.
- `outputs/mejoras_streamlit_grafo_conocimiento.md`: notas técnicas de ampliación.
