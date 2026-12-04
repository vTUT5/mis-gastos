# Mis Gastos

**Sube tu cartola y descubre en qué se te va la plata.**

Aplicación web para controlar gastos personales a partir de la cartola bancaria. La app lee la cartola (CSV o Excel), limpia las glosas crípticas del banco, categoriza cada movimiento automáticamente y muestra en un dashboard en qué se gasta, por mes y por categoría. Desde la Etapa 2 además aprende de tus correcciones, compara meses, controla presupuestos y detecta suscripciones.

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

**Etapa 2 (implementada)**

- **Correcciones que se aprenden por comercio.** Cambiar la categoría de un movimiento desde la tabla:
  - Se aplica a todos los movimientos de ese comercio **y del mismo tipo** (gasto o abono), ya guardados.
  - Se aplica también a las cartolas que subas después.
  - Un gasto no puede pasar a `Ingresos` (solo los abonos). Un abono sí puede cambiar de categoría sin tocar los gastos del mismo comercio, por ejemplo un reembolso.
  - Las categorías nuevas que creas quedan disponibles en los selectores.
- **Reglas aprendidas.** Un panel lista cada regla con su cantidad de movimientos. Al olvidar una regla, esos movimientos vuelven a clasificarse con `rules.json`.
- **Comparación mensual.**
  - Gráfico de barras apiladas por categoría con los últimos meses.
  - Frases del tipo "Este mes gastaste $X en Delivery, 25% más que el mes pasado".
  - Las frases de comparación solo aparecen si el mes anterior tiene movimientos.
- **Presupuestos mensuales por categoría.** Defines un tope por categoría y la app muestra lo gastado en el mes elegido. Cada presupuesto tiene un estado:
  - `ok`: por debajo del 80%.
  - `warning`: desde el 80%.
  - `excedido`: por encima del 100%.
  - Hay una alerta en la parte superior con el mes al que corresponde. Los presupuestos excedidos aparecen primero. El estado también se muestra como texto, no solo como color.
- **Detección de suscripciones.** Un comercio es suscripción si cumple una de estas dos vías:
  - **Por patrón:** monto estable (cada cobro dentro de ±5% de la mediana), día del mes consistente (±7 días, con cierre de mes contado como cercano), un solo cobro por mes y al menos 2 meses distintos. En categorías de gasto variable (supermercado, comida, delivery...) exige 3 meses, para no confundir un hábito con una suscripción.
  - **Por categoría:** su categoría es `Suscripciones`, aunque tenga un solo mes.
  - Una suscripción está **activa** si tuvo un cobro en los últimos 45 días respecto al gasto más reciente de tus datos. El total mensual suma solo las activas; las inactivas se cuentan aparte.
- **Limpieza extra de nombres.** Se quitan sufijos como `SUBSCR` o `SUSCRIPCION` y códigos de referencia alfanuméricos al final del nombre (por ejemplo `P2A1B3C`). Tokens cortos con sentido como `24H` o `PS5` se conservan.
- **Migración automática del esquema.** Si tu base de datos es de la Etapa 1, se actualiza al arrancar la app. Ver [Migración de la base de datos](#migración-de-la-base-de-datos).

## Migración de la base de datos

Al iniciar, el backend revisa si `backend/gastos.db` tiene el esquema de la Etapa 2 y, si le falta algo, lo migra:

- **Respaldo antes de tocar nada.** Se copia el archivo a `gastos.db.bak`. Si ese nombre ya existe, se usa uno con marca de tiempo (`gastos.db.<fecha>.bak`); nunca se sobrescribe un respaldo.
- **Transacción real.** En SQLite el `ALTER` y la creación de tablas se ejecutan en un único `BEGIN IMMEDIATE ... COMMIT`. Si algo falla a mitad, se hace `ROLLBACK` y la base queda como estaba, con el respaldo como red de seguridad.
- **Idempotente.** Con el esquema al día no hace nada y no crea más respaldos.
- **Otros motores.** Para PostgreSQL se usa `create_all` más `ADD COLUMN IF NOT EXISTS`. En producción esto debería resolverse con Alembic (migraciones versionadas); aquí se usa un puente liviano para un proyecto personal.

Ojo: el `.bak` es una copia completa de tus datos reales. Trátalo igual que la base (ver [Privacidad](#privacidad)).

## Arquitectura

```
┌──────────────────────────────┐
│  React 19 + Vite (5173)      │   componentes, hook de datos, filtros
└──────────────┬───────────────┘
               │  fetch /api/*  (proxy de Vite → localhost:8000)
┌──────────────▼───────────────┐
│  FastAPI (backend/app)       │
│   routers/   endpoints HTTP (uploads, transactions, budgets, insights)
│   services.py, deps.py       consultas compartidas, cabecera CSRF, validaciones
│   módulos puros              sin HTTP ni BD:
│     parser.py      cartola → movimientos
│     cleaning.py    glosa → comercio
│     classifier.py  comercio → categoría (rules.json)
│     months.py, insights.py, subscriptions.py, categories.py
│   migrations.py   esquema con respaldo .bak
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
│   │   ├── main.py            # composición de la app: routers, CORS, límite de tamaño
│   │   ├── routers/
│   │   │   ├── uploads.py     # POST /api/upload
│   │   │   ├── transactions.py# movimientos, resumen, correcciones, reglas, categorías
│   │   │   ├── budgets.py     # presupuestos
│   │   │   └── insights.py    # /api/monthly y /api/subscriptions
│   │   ├── services.py        # consultas compartidas y serialización (sin HTTP)
│   │   ├── deps.py            # cabecera CSRF y validación de mes y categoría
│   │   ├── months.py          # helpers puros de meses YYYY-MM
│   │   ├── insights.py        # series mensuales, cambios y estado de presupuestos (puro)
│   │   ├── subscriptions.py   # heurística de suscripciones (puro)
│   │   ├── categories.py      # validación y normalización de nombres de categoría (puro)
│   │   ├── migrations.py      # migración segura del esquema
│   │   ├── parser.py          # lectura de CSV/Excel y normalización
│   │   ├── cleaning.py        # limpieza de glosas
│   │   ├── classifier.py      # reglas por palabras clave
│   │   ├── rules.json         # palabras clave por categoría
│   │   ├── models.py          # transactions, merchant_rules, budgets
│   │   └── db.py              # engine, sesión, DATABASE_URL
│   ├── tests/                 # pytest
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── App.jsx            # composición de la pantalla y avisos
│   │   ├── api.js             # cliente HTTP (incluye cabecera CSRF)
│   │   ├── insights.js        # textos, alertas, cambios y reglas (lógica pura)
│   │   ├── hooks/
│   │   │   └── useDashboardData.js  # estado, filtros y recargas por grupo
│   │   ├── components/        # gráficos, presupuestos, suscripciones, reglas, tabla...
│   │   └── format.js, categoryColors.js
│   ├── vite.config.js         # proxy /api → http://localhost:8000
│   └── package.json
├── data/
│   └── cartola_ejemplo.csv    # cartola de ejemplo 100% inventada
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

La Etapa 2 no agrega dependencias nuevas.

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

La API queda en `http://localhost:8000`. La documentación interactiva está en `http://localhost:8000/docs`. La base de datos (`backend/gastos.db`) se crea sola al iniciar, o se migra si viene de la Etapa 1.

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

Para probar las correcciones: cambia la categoría de un movimiento desde la tabla y revisa que el comercio aparezca en "Reglas aprendidas". Para probar presupuestos, fija un tope en una categoría de gasto frecuente.

## Tests

```powershell
# Backend (desde backend/)
python -m pytest -q
# Frontend (desde frontend/)
npm test
```

- **Backend: 417 tests (pytest).** Cubren:
  - `test_parser.py`: detección de encabezado y columnas, formatos de montos y fechas, encodings, separadores, filas omitidas y errores.
  - `test_cleaning.py`: limpieza de glosas, incluidos los sufijos y códigos nuevos de la Etapa 2.
  - `test_classifier.py`: reglas por palabra completa, plural, prioridad de la keyword más larga y categoría por defecto.
  - `test_api.py`: endpoints, deduplicación al resubir, filtros, resumen, cabecera CSRF (403), límite de tamaño y borrado.
  - `test_smoke.py`: categorías disponibles y flujo completo de subida y resumen con la cartola de ejemplo.
  - `test_learning*.py`: correcciones que se aprenden, reglas por (comercio, tipo), aplicación a cartolas futuras, categorías nuevas y olvido de reglas.
  - `test_review_fixes.py`: casos de revisión de la Etapa 2: validación de categorías, nombres de comercio con caracteres especiales o `/` en la URL, y cabecera CSRF en todas las rutas que modifican datos.
  - `test_monthly_budgets_extra.py`: series mensuales, cambios entre meses, estados de presupuesto (umbrales exactos del 80% y 100%) y validaciones de mes y monto.
  - `test_insights_api.py`: endpoints de análisis (`/api/monthly`, `/api/subscriptions`) de extremo a extremo, con la cartola de ejemplo.
  - `test_subscriptions*.py`: detección por patrón y por categoría, ventana de actividad de 45 días y casos que no deben marcarse (compras frecuentes).
  - `test_migrations*.py`: migración de una BD con el esquema de la Etapa 1 (con respaldo `.bak`), idempotencia, no sobrescribir respaldos existentes, y fallo a mitad de la migración con rollback.
- **Frontend: 104 tests (Vitest).** Cubren:
  - `format.test.js` y `edge.test.js`: formato de montos, fechas, meses y porcentajes, incluidos casos límite del parseo de CLP.
  - `insights.test.js`: textos de comparación, alertas de presupuesto, reglas aprendidas y suscripciones activas o inactivas.
  - `categoryColors.test.js`: los colores por categoría deben ser distintos entre sí.

Los tests del backend usan una SQLite temporal, nunca `gastos.db`.

## API

Todas las rutas van bajo `/api`. Los meses se piden como `YYYY-MM`.

| Método | Ruta | Descripción | Requiere `X-Requested-With` |
|---|---|---|---|
| POST | `/api/upload` | Sube una cartola (campo `file`, multipart). Aplica las reglas aprendidas. | Sí |
| GET | `/api/transactions` | Lista movimientos. Filtros opcionales: `month`, `category`. | No |
| PATCH | `/api/transactions/{id}` | Cuerpo `{"category": "..."}`. Fija la categoría, aprende la regla (comercio, tipo) y recategoriza sus movimientos. | Sí |
| DELETE | `/api/transactions` | Borra todos los movimientos. Conserva reglas aprendidas y presupuestos. | Sí |
| GET | `/api/summary` | Totales, desglose por categoría y meses disponibles. Filtro opcional `month`. | No |
| GET | `/api/monthly` | Gasto por mes y categoría, cambios frente al mes anterior. Filtros: `months` (1 a 24, por defecto 6) y `month` (mes final). | No |
| GET | `/api/categories` | Categorías de `rules.json`, `Sin categoría`, `Ingresos`, y las creadas por el usuario. | No |
| GET | `/api/merchant-rules` | Reglas aprendidas, con `transaction_count` por comercio y tipo. | No |
| DELETE | `/api/merchant-rules/{merchant}` | Borra la regla de ese comercio y tipo (`?kind=expense` o `income`, por defecto `expense`) y reclasifica con `rules.json`. | Sí |
| GET | `/api/budgets` | Presupuestos con lo gastado y el estado para `month`. | No |
| PUT | `/api/budgets/{category}` | Crea o actualiza el tope. Cuerpo `{"limit": 150000}` (entero mayor que 0). Filtro opcional `month`. | Sí |
| DELETE | `/api/budgets/{category}` | Elimina el presupuesto de una categoría. | Sí |
| GET | `/api/subscriptions` | Suscripciones detectadas, con `active`, `monthly_total`, `count` (activas) e `inactive_count`. | No |

La cabecera obligatoria en los endpoints que modifican datos es `X-Requested-With: XMLHttpRequest`. Sin ella responden `403`.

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

Respuesta de `PATCH /api/transactions/{id}`: el movimiento actualizado, más `merchant`, `category` y `updated_count` (cuántos movimientos recategorizó la regla).

Errores:

- `400`: el archivo no se puede interpretar.
- `403`: falta la cabecera CSRF.
- `404`: movimiento, regla o presupuesto no encontrado.
- `413`: el archivo supera 5 MB.
- `422`: `month` no tiene el formato `YYYY-MM`, la categoría no es válida, se intentó poner `Ingresos` en un gasto, o el monto del presupuesto no es un entero válido.

## Decisiones técnicas

- **Reglas en JSON, no en código.** Agregar un comercio o corregir un falso positivo es editar `rules.json`, sin tocar Python ni redesplegar lógica.
- **Heurística de prioridad explícita.** La keyword más larga gana. Las palabras ambiguas (`PARIS`, `MAX`, `CLARO`) se reemplazaron por frases específicas (`TIENDAS PARIS`, `HBO MAX`, `CLARO CHILE`).
- **Parseo sin dependencia de pandas para CSV.** pandas se usa solo para leer Excel y para detectar fechas y NaN. Un CSV se lee con el módulo `csv` de la biblioteca estándar.
- **SQLite hoy, PostgreSQL mañana.** El acceso va por SQLAlchemy y la conexión sale de `DATABASE_URL`. Para PostgreSQL basta cambiar la URL e instalar `psycopg`, que aún no está en `requirements.txt`.
- **Deduplicación por (fecha, glosa, monto, tipo) con conteo.** Si un archivo trae dos movimientos idénticos legítimos, ambos se importan la primera vez. Resubir el mismo archivo no inserta nada porque se cuentan las ocurrencias ya guardadas, no solo su existencia.
- **Protección CSRF con cabecera personalizada.** Un formulario o un POST cross-site no puede fijar `X-Requested-With` sin pasar por preflight CORS, y el backend solo acepta orígenes `localhost:5173`.
- **AbortController en el frontend.** Cada cambio de mes o categoría cancela la petición anterior, así una respuesta lenta no pisa la selección actual.
- **Reglas aprendidas por (comercio, tipo).** Un comercio puede tener una regla para sus gastos y otra para sus abonos. Así una devolución no arrastra la categoría de las compras.
- **Suscripciones con una heurística explicable en vez de ML.** Con pocos meses de datos, un modelo entrenado daría resultados opacos. Las reglas (monto, día, un cobro por mes, meses mínimos) se pueden leer, probar y ajustar una a una.
- **Lógica pura separada de HTTP.** `months`, `insights`, `subscriptions` y `categories` no importan FastAPI ni la BD, así se testean directo. Los routers solo validan, llaman a `services` y devuelven JSON.
- **Recargas por grupo en el frontend.** `useDashboardData` sabe qué datos cambia cada acción (por ejemplo, fijar un presupuesto no toca los movimientos) y recarga solo esos grupos, con un AbortController por grupo.

## Privacidad

- Los datos se procesan en tu computador. La app no envía cartolas a servicios externos y guarda todo en una SQLite local.
- El `.gitignore` bloquea `*.csv`, `*.xlsx`, `*.xls`, `*.pdf`, `*.db`, `*.db-wal`, `*.db-shm`, `*.bak`, `.env` y `data/*`. La única excepción es `data/cartola_ejemplo.csv`, que está 100% inventado. `*.bak` existe porque la migración deja copias de la base con tus datos reales.
- **Nunca subas tu cartola real ni tus respaldos.** Traen tu RUT, números de cuenta y movimientos.

## Limitaciones conocidas

- Un solo formato genérico. No hay perfiles por banco, así que una cartola con columnas muy distintas puede no detectarse.
- Las fechas sin año (`01/09`) no se soportan. Esas filas se cuentan en `skipped`; si ninguna fila del archivo es legible, la API responde `400`.
- Si la columna de monto no trae signo, todos los movimientos se interpretan como ingresos y se muestra un aviso.
- Límite de 5 MB. El archivo se valida después de recibirlo completo, así que el control no evita leer el archivo en memoria.
- La deduplicación no es atómica: dos subidas concurrentes del mismo archivo pueden insertar filas repetidas. No hay constraint único porque las filas idénticas legítimas son válidas.
- Carrera entre subir una cartola y corregir una categoría: si ocurren a la vez, las filas nuevas pueden quedar con la categoría anterior a la regla. Repetir la corrección lo alinea.
- Los comercios cargados antes de la Etapa 2 conservan el nombre limpiado con las reglas antiguas. Volver a subir la cartola después de "Borrar todos los datos" los normaliza. Las reglas aprendidas y los presupuestos se conservan en ese borrado.
- Las categorías no admiten `/` ni `\`.
- Un presupuesto tiene un solo tope mensual, que se aplica a todos los meses. No hay topes distintos por mes.
- La heurística de suscripciones es una estimación: puede fallar con cobros anuales (no detecta un cobro al año) y con comercios que cambian de monto.
- En Excel solo se lee la primera hoja.

## Roadmap

**Etapa 2 (hecha)**

- ~~Corrección de categorías que aprende por comercio.~~
- ~~Gráficos mensuales comparativos.~~
- ~~Presupuestos por categoría con alertas.~~
- ~~Detección de suscripciones recurrentes.~~

**Etapa 3**

- Clasificación con IA para comercios no reconocidos.
- Perfiles de lectura por banco.
- Login multiusuario.
- PostgreSQL como base de datos por defecto, con migraciones Alembic.

## Autor

[GitHub @vTUT5](https://github.com/vTUT5)
