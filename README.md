# Mis Gastos

**Sube tu cartola y descubre en qué se te va la plata.**

Aplicación web para controlar gastos personales a partir de la cartola bancaria. La app lee la cartola (CSV o Excel), limpia las glosas crípticas del banco, categoriza cada movimiento automáticamente y muestra en un dashboard en qué se gasta, por mes y por categoría.

## El problema

Las cartolas de los bancos chilenos traen glosas como `COMPRA NAC 4413 PAYU*RAPPI` o `DL*NETFLIX.COM`, sin categoría ni orden. Revisarlas a mano para saber cuánto va a delivery, supermercado o suscripciones es lento, y las planillas se rompen con cada formato distinto. Mis Gastos automatiza esa lectura: el movimiento se convierte en un comercio legible (`RAPPI`) y en una categoría (`Delivery`) sin que tengas que configurar nada.

> **[Espacio para captura o GIF del dashboard]**
> Reemplazar esta línea por `![Dashboard](docs/dashboard.gif)` cuando exista el archivo.

## Funcionalidades

**Etapa 1 (MVP, implementada)**

- **Carga de cartolas** en `.csv`, `.xlsx` o `.xls` (máximo 5 MB), por botón o arrastrando el archivo.
- **Detección flexible de columnas:**
  - Columnas de cargo/abono o una sola columna de monto con signo.
  - Filas basura antes del encabezado (se busca el encabezado en las primeras 20 filas).
  - Separador `;` o `,` detectado automáticamente.
  - Encodings UTF-8 (con o sin BOM) y latin-1 como respaldo.
  - Montos en formato chileno (`12.300`, `1.234,50`, `$12.300`, `(12.300)`, `12.300-`) y fechas `dd/mm/aaaa`, `dd-mm-aa`, `aaaa-mm-dd` o serial de Excel.
- **Limpieza de glosas:** quita prefijos de procesadores (`COMPRA NAC`, `PAYU*`, `MP *`, `MERPAGO*`), fechas, números de terminal y sufijos de ciudad. `COMPRA NAC 4413 PAYU*RAPPI` queda como `RAPPI`.
- **Clasificación por reglas** en `backend/app/rules.json`:
  - Coincidencia por palabra completa, con plural opcional (`DOMINO` calza con `DOMINOS`).
  - Si varias palabras calzan, gana la más larga (`UBER EATS` gana a `UBER`).
  - Los ingresos se marcan siempre como `Ingresos`.
- **Deduplicación al resubir:** volver a subir la misma cartola no inserta nada. Dos movimientos idénticos legítimos dentro del mismo archivo (dos cafés el mismo día) se conservan.
- **Dashboard:**
  - Tarjetas con total gastado, total de ingresos, número de movimientos y categoría principal.
  - Gráfico donut por categoría. Al hacer clic en una categoría se filtra la tabla.
  - Tabla de movimientos filtrable por mes, categoría y texto libre.
- **Aviso de filas no leídas:** la respuesta indica cuántas filas se omitieron (fecha ilegible o monto vacío) en vez de fallar en silencio.

## Arquitectura

```
┌──────────────────────────────┐
│  React 19 + Vite (5173)      │   componentes, filtros, gráfico
└──────────────┬───────────────┘
               │  fetch /api/*  (proxy de Vite → localhost:8000)
┌──────────────▼───────────────┐
│  FastAPI (backend/app)       │
│   parser.py     cartola → movimientos
│   cleaning.py   glosa → comercio
│   classifier.py comercio → categoría (rules.json)
└──────────────┬───────────────┘
               │  SQLAlchemy 2.x
┌──────────────▼───────────────┐
│  SQLite (backend/gastos.db)  │   o PostgreSQL con DATABASE_URL
└──────────────────────────────┘
```

Estructura del proyecto:

```
mis-gastos/
├── backend/
│   ├── app/
│   │   ├── main.py          # endpoints, validaciones, deduplicación
│   │   ├── parser.py        # lectura de CSV/Excel y normalización
│   │   ├── cleaning.py      # limpieza de glosas
│   │   ├── classifier.py    # reglas por palabras clave
│   │   ├── rules.json       # palabras clave por categoría
│   │   ├── models.py        # tabla transactions
│   │   └── db.py            # engine, sesión, DATABASE_URL
│   ├── tests/               # pytest
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.jsx          # estado, filtros y carga de datos
│   │   ├── api.js           # cliente HTTP (incluye cabecera CSRF)
│   │   ├── components/      # UploadZone, SummaryCards, gráfico, tabla...
│   │   └── format.js, categoryColors.js
│   ├── vite.config.js       # proxy /api → http://localhost:8000
│   └── package.json
├── data/
│   └── cartola_ejemplo.csv  # cartola de ejemplo 100% inventada
└── .gitignore
```

## Tecnologías

| Capa | Tecnología | Versión |
|---|---|---|
| API | FastAPI | 0.165.0 |
| Servidor | Uvicorn | 0.55.0 |
| Datos | pandas (solo lectura de Excel) | 3.1.2 |
| Excel | openpyxl (`.xlsx`), xlrd (`.xls`) | 3.1.5 / 2.0.2 |
| ORM | SQLAlchemy | 2.1.9 |
| Subida de archivos | python-multipart | 0.0.34 |
| Tests backend | pytest, httpx | 9.2.0 / 0.29.0 |
| UI | React, React DOM | ^19.3.1 |
| Gráficos | Recharts | ^3.11.3 |
| Build y dev server | Vite, @vitejs/plugin-react | ^8.4.0 / ^6.3.0 |
| Tests frontend | Vitest | ^5.1.2 |
| Lint | oxlint | ^1.94.0 |

## Instalación y uso local

Requisitos: Python 3 con `venv` y Node.js con npm. Usa **dos terminales**.

### 1. Backend

Desde PowerShell (Windows):

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --reload --port 8000
```

En macOS o Linux: `python3 -m venv .venv`, `source .venv/bin/activate` y el resto igual.

Si PowerShell bloquea la activación del entorno, ejecuta una vez `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

La API queda en `http://localhost:8000`. La documentación interactiva está en `http://localhost:8000/docs`. La base de datos (`backend/gastos.db`) se crea sola al iniciar.

### 2. Frontend

En otra terminal, desde la raíz del proyecto:

```powershell
cd frontend
npm install
npm run dev
```

Abre **http://localhost:5173**. Vite redirige las llamadas `/api` al backend en el puerto 8000.

### 3. Probar con la cartola de ejemplo

Sube `data/cartola_ejemplo.csv` desde la página. Es una cartola inventada de septiembre a noviembre de 2026 y trae ingresos, gastos en varias categorías y algunos montos repetidos.

## Tests

```powershell
# Backend (desde backend/)
python -m pytest -q
# Frontend (desde frontend/)
npm test
```

- **Backend: 148 tests (pytest).** Cubren:
  - `test_parser.py`: detección de encabezado y columnas, formatos de montos y fechas, encodings, separadores, filas omitidas y errores.
  - `test_cleaning.py`: limpieza de glosas.
  - `test_classifier.py`: reglas por palabra completa, plural, prioridad de la keyword más larga y categoría por defecto.
  - `test_api.py`: endpoints, deduplicación al resubir, filtros, resumen, cabecera CSRF (403), límite de tamaño y borrado.
  - `test_smoke.py`: categorías disponibles y flujo completo de subida y resumen con la cartola de ejemplo.
- **Frontend: 11 tests (Vitest).** Cubren el formato de montos, fechas, meses y porcentajes (`format.test.js`), y los colores por categoría, que deben ser distintos entre sí (`categoryColors.test.js`).

Los tests del backend usan una SQLite temporal, nunca `gastos.db`.

## API

Todas las rutas van bajo `/api`.

| Método | Ruta | Descripción | Requiere `X-Requested-With` |
|---|---|---|---|
| POST | `/api/upload` | Sube una cartola (campo `file`, multipart). | Sí |
| GET | `/api/transactions` | Lista movimientos. Filtros opcionales: `month=YYYY-MM`, `category`. | No |
| GET | `/api/summary` | Totales, desglose por categoría y meses disponibles. Filtro opcional `month`. | No |
| GET | `/api/categories` | Categorías de `rules.json` más `Sin categoría` e `Ingresos`. | No |
| DELETE | `/api/transactions` | Borra todos los movimientos. | Sí |

La cabecera obligatoria es `X-Requested-With: XMLHttpRequest`. Sin ella, POST y DELETE responden `403`.

Respuesta de `POST /api/upload`:

```json
{
  "imported": 81,
  "duplicates": 0,
  "total_rows": 81,
  "skipped": 0,
  "warning": null
}
```

- `imported`: movimientos nuevos guardados.
- `duplicates`: movimientos del archivo que ya existían.
- `total_rows`: movimientos leídos del archivo.
- `skipped`: filas con fecha ilegible o monto vacío.
- `warning`: texto cuando el monto no trae signo y todo se interpretó como ingreso; `null` en el resto de los casos.

Errores: `400` si el archivo no se puede interpretar, `413` si supera 5 MB, `403` sin cabecera CSRF y `422` si `month` no tiene el formato `YYYY-MM`.

## Decisiones técnicas

- **Reglas en JSON, no en código.** Agregar un comercio o corregir un falso positivo es editar `rules.json`, sin tocar Python ni redesplegar lógica.
- **Heurística de prioridad explícita.** La keyword más larga gana. Las palabras ambiguas (`PARIS`, `MAX`, `CLARO`) se reemplazaron por frases específicas (`TIENDAS PARIS`, `HBO MAX`, `CLARO CHILE`).
- **Parseo sin dependencia de pandas para CSV.** pandas se usa solo para leer Excel y para detectar fechas y NaN. Un CSV se lee con el módulo `csv` de la biblioteca estándar.
- **SQLite hoy, PostgreSQL mañana.** El acceso va por SQLAlchemy y la conexión sale de `DATABASE_URL`. Para PostgreSQL basta cambiar la URL e instalar `psycopg`, que aún no está en `requirements.txt`.
- **Deduplicación por (fecha, glosa, monto, tipo) con conteo.** Si un archivo trae dos movimientos idénticos legítimos, ambos se importan la primera vez. Resubir el mismo archivo no inserta nada porque se cuentan las ocurrencias ya guardadas, no solo su existencia.
- **Protección CSRF con cabecera personalizada.** Un formulario o un POST cross-site no puede fijar `X-Requested-With` sin pasar por preflight CORS, y el backend solo acepta orígenes `localhost:5173`.
- **AbortController en el frontend.** Cada cambio de mes o categoría cancela la petición anterior, así una respuesta lenta no pisa la selección actual.

## Privacidad

- Los datos se procesan en tu computador. La app no envía cartolas a servicios externos y guarda todo en una SQLite local.
- El `.gitignore` bloquea `*.csv`, `*.xlsx`, `*.xls`, `*.pdf`, `*.db`, `.env` y `data/*`. La única excepción es `data/cartola_ejemplo.csv`, que está 100% inventado.
- **Nunca subas tu cartola real.** Trae tu RUT, números de cuenta y movimientos.

## Limitaciones conocidas

- Un solo formato genérico. No hay perfiles por banco, así que una cartola con columnas muy distintas puede no detectarse.
- Las fechas sin año (`01/09`) no se soportan. Esas filas se cuentan en `skipped`; si ninguna fila del archivo es legible, la API responde `400`.
- Si la columna de monto no trae signo, todos los movimientos se interpretan como ingresos y se muestra un aviso.
- Límite de 5 MB. El archivo se valida después de recibirlo completo, así que el control no evita leer el archivo en memoria.
- La deduplicación no es atómica: dos subidas concurrentes del mismo archivo pueden insertar filas repetidas. No hay constraint único porque las filas idénticas legítimas son válidas.
- En Excel solo se lee la primera hoja.
- Las categorías nuevas aparecen en el filtro al recargar la página.

## Roadmap

**Etapa 2**

- Corrección de categorías que aprende por comercio.
- Gráficos mensuales comparativos.
- Presupuestos por categoría con alertas.
- Detección de suscripciones recurrentes.

**Etapa 3**

- Clasificación con IA para comercios no reconocidos.
- Perfiles de lectura por banco.
- Login multiusuario.
- PostgreSQL como base de datos por defecto.

## Autor

[GitHub @vTUT5](https://github.com/vTUT5)
