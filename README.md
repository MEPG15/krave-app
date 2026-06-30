# KRAVE App

Aplicación web para la gestión de **inventario, pedidos y caja** del negocio de
comidas **Krave**.

## Stack técnico

- **Backend:** [FastAPI](https://fastapi.tiangolo.com/) + [SQLAlchemy 2.0](https://www.sqlalchemy.org/)
- **Base de datos:** SQLite (desarrollo local)
- **Frontend:** plantillas server-rendered con Jinja2 (sin build de Node)
- **Autenticación:** sesiones firmadas (cookie `httpOnly`, `SameSite=Lax`) y
  contraseñas con hash **bcrypt**

## Roles (RBAC)

| Rol | Acceso |
|-----|--------|
| **SuperAdministrador** | Total: datos maestros, recetas, usuarios |
| **Operador** | Restringido: ventas, inventario final y egresos diarios |

> Las **recetas son inamovibles para el Operador**: solo el SuperAdministrador
> puede crearlas o editarlas.

## Modelo de datos (Sprint 1)

- `usuarios` — cuentas con rol y contraseña hasheada.
- `insumos` — materia prima medible (`stock_actual`, `stock_teorico`).
- `productos` — productos/platos finales que se venden.
- `recetas` — relación N:M Producto↔Insumo con la cantidad por unidad.

## Módulo de ventas (Sprint 2)

- `ventas` / `venta_items` — registro de ventas del operador.
- **Traductor NLP** ([app/llm.py](app/llm.py)): interpreta pedidos en lenguaje
  natural (copiados de WhatsApp) y extrae canal, método de pago y productos con
  cantidades. El operador valida/corrige antes de guardar.
- Al confirmar, se **descuenta el inventario teórico** de los insumos según la
  receta de cada producto vendido.

## Módulo de compras y costos (Sprint 3)

- `compras` / `compra_items` y `lotes_inmedibles`.
- **Compras por NLP**: el SuperAdmin pega la compra en lenguaje natural; la IA
  mapea los términos a los insumos reales del maestro.
- **Costo Promedio Ponderado**: al comprar un insumo medible se recalcula su
  costo promedio, actualizando dinámicamente el costo de producción de los platos.
- **Insumos inmedibles** (sal, aderezos): su costo de lote se reparte entre los
  platos vendidos del periodo → **Costo de Merma por Plato** (ver [app/costos.py](app/costos.py)).
- Reporte en **/admin/costos**: costo real y margen por producto.

## Traductor NLP (Google Gemini, gratuito)

El traductor usa **Google Gemini** (`gemini-1.5-flash`) vía `google-generativeai`.
La clave se lee de un archivo `.env` local con `python-dotenv`:

```
GEMINI_API_KEY=tu-api-key
```

Copia [.env.example](.env.example) como `.env` y completa tu clave. El `.env`
está en `.gitignore` (no se sube). Sin clave, la app sigue funcionando: el
usuario carga ventas/compras manualmente (degradación segura).

## Puesta en marcha (Windows / PowerShell)

```powershell
# 1. Crear y activar entorno virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependencias
pip install -r requirements.txt

# 3. Ejecutar la app
python run.py
```

Abre <http://127.0.0.1:8000>. En el primer arranque se mostrará el **asistente
de configuración** para crear la cuenta del SuperAdministrador.

## Flujo de inicialización

1. Al no existir ningún SuperAdmin, la app redirige a `/setup`.
2. Se crea la cuenta del SuperAdministrador (inicia sesión automáticamente).
3. Desde el **Panel** se registran insumos, productos, recetas y operadores.

## Estructura del proyecto

```
APP/
├── app/
│   ├── main.py            # App FastAPI, middlewares, ruteo raíz
│   ├── config.py          # Configuración y clave de sesión
│   ├── database.py        # Motor y sesión SQLAlchemy
│   ├── models.py          # Esquema relacional (RBAC + insumos/productos/recetas)
│   ├── security.py        # Hash y verificación de contraseñas
│   ├── dependencies.py    # Autenticación y control de accesos
│   ├── web.py             # Plantillas y mensajes flash
│   ├── routers/           # auth, setup, admin, operador
│   ├── templates/         # Vistas Jinja2
│   └── static/css/        # Estilos
├── instance/              # DB y secretos locales (ignorado por git)
├── requirements.txt
├── run.py
└── MANUAL_OPERADOR.md
```

## Notas de seguridad

- Las contraseñas se almacenan únicamente como hash bcrypt.
- Consultas vía ORM (parametrizadas) → mitigación de inyección SQL.
- Cabeceras de seguridad: CSP, `X-Frame-Options`, `X-Content-Type-Options`.
- En producción establece `KRAVE_DEBUG=0` (cookies `secure`/HTTPS) y define
  `KRAVE_SECRET_KEY`.
