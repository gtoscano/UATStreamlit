# Congruencia y Pertinencia Disciplinar — UAT

Sistema de análisis de coherencia y pertinencia disciplinar para la Universidad Autónoma de Tamaulipas.

## Requisitos

- Python 3.10 o superior
- [pipenv](https://pipenv.pypa.io/)

## Instalación

```bash
# Clonar o copiar el proyecto
cd uat_streamlit

# Instalar dependencias
pipenv install
```

## Ejecución

```bash
pipenv run streamlit run app.py
```

Se abrirá automáticamente en el navegador en `http://localhost:8501`.

## Importación de datos

### Opción 1: Importación rápida (recomendada)

1. Colocar los archivos CSV en la carpeta `uploads/`:
   - `Disciplina.csv` — Áreas, disciplinas y subdisciplinas
   - `Grados.csv` — Profesores y sus grados académicos
   - `Base-de-datos-oct-2025.csv` — Materias y asignaciones profesor-materia
2. En la aplicación, ir a **Importar CSVs**
3. Hacer clic en **"Importar CSVs predeterminados y calcular métricas"**

Esto importa los tres archivos en orden y ejecuta el cómputo de métricas automáticamente.

### Opción 2: Importación individual

En **Importar CSVs**, usar las pestañas individuales para subir cada archivo por separado. El orden de importación debe ser:

1. **Disciplinas** — Áreas, disciplinas y subdisciplinas
2. **Grados Académicos** — Crear los 4 niveles (Licenciatura, Especialidad, Maestría, Doctorado)
3. **Grados de Profesores** — Profesores y su formación académica
4. **Materias y Asignaciones** o **Base de Datos (Oct 2025)** — Materias y asignaciones profesor-materia

Después de importar, ir a **Ejecutar Métricas** para calcular coherencia y pertinencia.

## Métricas

### Coherencia

Mide la consistencia de la formación académica del profesor. Un valor alto indica que sus grados académicos son en áreas disciplinares relacionadas entre sí.

### Pertinencia

Mide qué tan alineada está la formación del profesor con las materias que imparte. Se calcula por separado para cada nivel de grado:

- **Pert. Lic.** — Pertinencia de la formación de licenciatura
- **Pert. Esp.** — Pertinencia de la formación de especialidad
- **Pert. Maes.** — Pertinencia de la formación de maestría
- **Pert. Doc.** — Pertinencia de la formación de doctorado

Las métricas se agregan a nivel de profesor, programa académico y unidad académica (DES).

## Estructura del proyecto

```
uat_streamlit/
├── app.py              # Aplicación principal
├── database.py         # Esquema de base de datos y funciones auxiliares
├── storage.sqlite      # Base de datos SQLite (se crea automáticamente)
├── Pipfile             # Dependencias (pipenv)
├── requirements.txt    # Dependencias (pip)
└── uploads/            # Archivos CSV para importación
```
