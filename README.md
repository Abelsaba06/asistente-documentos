# Asistente de documentos

Aplicación web que permite subir un documento (TXT o PDF), resumirlo y
hacerle preguntas. Las respuestas se generan solo a partir del contenido
del documento y citan los fragmentos usados; si la respuesta no está en
el documento, lo dice en vez de inventarla.

## Cómo ejecutarlo con Docker

1. Crea un archivo `.env` a partir de `.env.example` y añade tu clave de
   Groq.
2. Construye la imagen:

   ```bash
   docker build -t asistente-documentos .
   ```

3. Arranca el contenedor pasando la clave al ejecutarlo:

   ```bash
   docker run --rm --env-file .env -p 8000:8000 asistente-documentos
   ```

4. Abre http://127.0.0.1:8000/ y sube `ejemplo.txt` para probarlo.

## Cómo ejecutarlo en local

```bash
python -m venv .venv
pip install -r requirements.txt
uvicorn main:app --reload
```

## Arquitectura

- `main.py`: API con FastAPI. Subida de documentos, extracción de texto
  (TXT y PDF con pypdf), guardado en SQLite, troceado en fragmentos,
  selección de los fragmentos relevantes para cada pregunta y endpoints
  de resumen y preguntas.
- `llm.py`: capa de proveedor del modelo. Es el único archivo que habla
  con la API externa (Groq, compatible con el formato de OpenAI), así
  que cambiar de proveedor o de modelo no toca el resto de la app.
- `static/index.html`: front mínimo en HTML, CSS y JavaScript, sin
  frameworks.

## Decisiones

- Respuestas con citas: cada fragmento va numerado y el modelo debe
  citar `[n]`; si la respuesta no consta en el documento, responde
  «No consta en el documento».
- La clave nunca entra en el repositorio ni en la imagen Docker: vive
  en `.env`, ignorado por Git y por Docker, y se pasa al arrancar.
- Recuperación por palabras clave en vez de embeddings: suficiente para
  un documento y sin dependencias extra; es la primera mejora prevista.

## Limitaciones

- La búsqueda de fragmentos es por coincidencia de palabras, no
  semántica.
- SQLite dentro del contenedor es efímera: al parar el contenedor se
  pierden los documentos subidos.
- Sin autenticación ni gestión de usuarios: pensado para uso local.

## Siguientes pasos

- Embeddings y búsqueda vectorial para la recuperación.
- Volumen Docker para persistir la base de datos.
- Tests de los endpoints.