import os
import sys
import json
import argparse
import tempfile
import re
import mariadb

from pathlib import Path


# ==========================================================
# CONFIGURACION
# ==========================================================

OUTPUT_DIR = Path("/var/www/apsy/assets/countries")

DB_CONFIG = {
    "host": os.getenv("DB_HOST", "127.0.0.1"),
    "port": int(os.getenv("DB_PORT", "3306")),
    "user": os.getenv("DB_USER", "itech01"),
    "password": os.getenv("DB_PASSWORD", "Login2Help"),
    "database": os.getenv("DB_NAME", "developer")
}


# ==========================================================
# VALIDAR IDENTIFICADORES SQL
# ==========================================================

def identifier(value):

    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", value):
        raise ValueError(f"Identificador SQL inválido: {value}")

    return f"`{value}`"


# ==========================================================
# CONEXION
# ==========================================================

def conectar():

    return mariadb.connect(**DB_CONFIG)


# ==========================================================
# CONSULTAR PAIS
# ==========================================================

def obtener_pais(cursor, iso):

    cursor.execute("""
        SELECT
            id,
            codigotel,
            bandera,
            nombre,
            iso2,
            iso3
        FROM paises
        WHERE UPPER(iso2) = ?
        LIMIT 1
    """, (iso,))

    row = cursor.fetchone()

    if not row:
        raise ValueError(f"País no encontrado: {iso}")

    return dict(zip(
        [column[0] for column in cursor.description],
        row
    ))


# ==========================================================
# ESTRUCTURA DEL PAIS
# ==========================================================

def obtener_estructura(cursor, idpais):

    cursor.execute("""
        SELECT
            id,
            idpais,
            tabla,
            campo_padre,
            orden
        FROM estructura_pais
        WHERE idpais = ?
        ORDER BY orden, id
    """, (idpais,))

    columns = [column[0] for column in cursor.description]

    return [
        dict(zip(columns, row))
        for row in cursor.fetchall()
    ]


# ==========================================================
# URLS DEL PAIS
# ==========================================================

def obtener_urls(cursor, idpais):

    cursor.execute("""
        SELECT
            codigo,
            url
        FROM url_pais
        WHERE idpais = ?
          AND estado = 1
        ORDER BY codigo
    """, (idpais,))

    return {
        codigo: url
        for codigo, url in cursor.fetchall()
    }


# ==========================================================
# VALIDAR TABLA Y CAMPOS
# ==========================================================

def obtener_columnas(cursor, tabla):

    cursor.execute("""
        SELECT COLUMN_NAME
        FROM information_schema.COLUMNS
        WHERE TABLE_SCHEMA = DATABASE()
          AND TABLE_NAME = ?
    """, (tabla,))

    return [row[0] for row in cursor.fetchall()]


# ==========================================================
# CARGAR DATOS DE CADA NIVEL
# ==========================================================

def obtener_datos(cursor, estructura):

    niveles = []

    for nivel in estructura:

        tabla = nivel["tabla"]
        campo_padre = nivel["campo_padre"]

        # Validar nombres SQL

        tabla_sql = identifier(tabla)
        campo_sql = identifier(campo_padre)

        columnas = obtener_columnas(cursor, tabla)

        if not columnas:
            raise ValueError(f"No existe la tabla: {tabla}")

        if campo_padre not in columnas:
            raise ValueError(
                f"No existe {campo_padre} en {tabla}"
            )

        if "id" not in columnas:
            raise ValueError(f"{tabla} no tiene columna id")

        # Consultar registros

        cursor.execute(
            f"SELECT * FROM {tabla_sql} ORDER BY {campo_sql}, `id`"
        )

        nombres = [column[0] for column in cursor.description]

        registros = [
            dict(zip(nombres, row))
            for row in cursor.fetchall()
        ]

        # Agrupar por campo padre

        agrupados = {}

        for registro in registros:

            padre = registro[campo_padre]

            # No necesitamos repetir el ID del padre
            # dentro de cada elemento del JSON.

            registro.pop(campo_padre, None)

            agrupados.setdefault(padre, []).append(registro)

        niveles.append({
            "tabla": tabla,
            "campo_padre": campo_padre,
            "orden": nivel["orden"],
            "datos": agrupados
        })

    return niveles


# ==========================================================
# CONSTRUIR JERARQUIA DINAMICA
# ==========================================================

def construir_arbol(niveles, indice, idpadre):

    if indice >= len(niveles):
        return []

    nivel = niveles[indice]

    registros = nivel["datos"].get(idpadre, [])

    resultado = []

    for registro in registros:

        item = registro.copy()

        if indice + 1 < len(niveles):

            siguiente = niveles[indice + 1]

            item[siguiente["tabla"]] = construir_arbol(
                niveles,
                indice + 1,
                registro["id"]
            )

        resultado.append(item)

    return resultado


# ==========================================================
# GENERAR JSON
# ==========================================================

def generar(iso):

    iso = iso.strip().upper()

    if not re.fullmatch(r"[A-Z]{2}", iso):
        raise ValueError("El ISO2 debe contener dos letras.")

    conexion = conectar()

    try:

        cursor = conexion.cursor()

        # --------------------------------------------------
        # PAIS
        # --------------------------------------------------

        pais = obtener_pais(cursor, iso)

        print(f"País: {pais['nombre']}")

        # --------------------------------------------------
        # ESTRUCTURA
        # --------------------------------------------------

        estructura = obtener_estructura(
            cursor,
            pais["id"]
        )

        print(f"Niveles encontrados: {len(estructura)}")

        # --------------------------------------------------
        # URLS
        # --------------------------------------------------

        urls = obtener_urls(
            cursor,
            pais["id"]
        )

        print(f"URLs encontradas: {len(urls)}")

        # --------------------------------------------------
        # DATOS GEOGRAFICOS
        # --------------------------------------------------

        niveles = obtener_datos(
            cursor,
            estructura
        )

        ubicacion = {}

        if niveles:

            primera = niveles[0]

            ubicacion[primera["tabla"]] = construir_arbol(
                niveles,
                0,
                pais["id"]
            )

        # --------------------------------------------------
        # METADATA FINAL
        # --------------------------------------------------

        metadata = {
            "pais": pais,
            "urls": urls,

            "estructura": [
                {
                    "tabla": nivel["tabla"],
                    "campo_padre": nivel["campo_padre"],
                    "orden": nivel["orden"]
                }
                for nivel in niveles
            ],

            "ubicacion": ubicacion
        }

        # --------------------------------------------------
        # GUARDAR ARCHIVO
        # --------------------------------------------------

        OUTPUT_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        destino = OUTPUT_DIR / f"{iso}.json"

        contenido = json.dumps(
            metadata,
            ensure_ascii=False,
            indent=4,
            default=str
        )

        # Escritura atómica: nunca deja un JSON incompleto.

        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=OUTPUT_DIR,
            suffix=".tmp",
            delete=False
        ) as archivo:

            archivo.write(contenido)
            temporal = archivo.name

        os.replace(temporal, destino)

        print("--------------------------------")
        print(f"JSON generado correctamente:")
        print(destino)
        print(f"Tamaño: {destino.stat().st_size:,} bytes")
        print("--------------------------------")

    finally:

        conexion.close()


# ==========================================================
# MAIN
# ==========================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Generador de metadata de países APSY"
    )

    parser.add_argument(
        "iso",
        help="ISO2 del país. Ejemplo: CR"
    )

    args = parser.parse_args()

    try:

        generar(args.iso)

    except Exception as error:

        print(f"ERROR: {error}", file=sys.stderr)
        sys.exit(1)
