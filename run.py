"""Lanzador de desarrollo para la app Krave.

Uso:
    python run.py

Levanta el servidor en http://127.0.0.1:8000 con recarga automática.
"""

import uvicorn

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="127.0.0.1", port=8000, reload=True)
