import re
from pathlib import Path
from starlette.datastructures import UploadFile
from datetime import datetime, timezone
from cryptography.hazmat.primitives.serialization.pkcs12 import load_key_and_certificates
from cryptography import x509
from cryptography.x509.oid import NameOID
from modules.db import ejecutar_api

P12_STORAGE_DIR = Path("/app/p12")

def validar_p12(p12_bytes: bytes, pin: str) -> dict:
    try:

        private_key, cert, additional_certs = load_key_and_certificates(
            p12_bytes,
            pin.encode("utf-8")
        )

    except Exception as exc:
        
        raise ValueError("Llave criptográfica inválida o PIN incorrecto.") from exc

    if cert is None:
        
        raise ValueError("El archivo .p12 no contiene un certificado válido.")

    now = datetime.now(timezone.utc)
    
    exp_utc = cert.not_valid_after_utc
    
    if now > exp_utc:
        
        raise ValueError("El certificado criptográfico está vencido.")

    cn_attrs = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
    
    cn = cn_attrs[0].value if cn_attrs else ""

    serial_attrs = cert.subject.get_attributes_for_oid(NameOID.SERIAL_NUMBER)
    
    serial_number = serial_attrs[0].value if serial_attrs else ""

    return {
        "cn": cn,
        "serial_number": serial_number,
        "exp_p12": exp_utc.strftime("%Y-%m-%d %H:%M:%S"),
    }

def _sanitizar_id(identificador: str) -> str:
    
    limpio = re.sub(r"[^A-Za-z0-9_-]", "", str(identificador or "").strip())
    
    if not limpio:
        raise ValueError("Identificador de usuario/contribuyente inválido para el archivo .p12.")
    
    return limpio


def delete_p12(identificador: str, ruta_anterior: str | None = None) -> None:

    base_dir = P12_STORAGE_DIR.resolve()

    if not base_dir.exists():
        return

    if ruta_anterior:
        candidata = (base_dir / Path(ruta_anterior).name).resolve()
        if candidata.parent == base_dir and candidata.exists() and candidata.is_file():
            candidata.unlink()

    clave = _sanitizar_id(identificador)

    for archivo in base_dir.glob(f"{clave}*.p12"):
        if archivo.is_file():
            archivo.unlink()


async def save_p12(
    idsucursal = None,
    identificador: str = '',
    pin_criptografica: str = '',
    llave_archivo: UploadFile | None = None,
    ruta_anterior: str | None = None,
) -> dict:
    
    pin = str(pin_criptografica or "").strip()
   
    if not pin:
        raise ValueError("El PIN de la llave criptográfica es obligatorio.")

    if not isinstance(llave_archivo, UploadFile) or not llave_archivo.filename:
        raise ValueError(f"Debe adjuntar el archivo de llave criptográfica (.p12).")

    p12_bytes = await llave_archivo.read()
   
    if not p12_bytes:
        raise ValueError("El archivo de llave criptográfica está vacío.")

    cert_info = validar_p12(p12_bytes, pin)

    clave = _sanitizar_id(identificador)

    P12_STORAGE_DIR.mkdir(parents=True, exist_ok=True)

    delete_p12(clave, ruta_anterior=ruta_anterior)

    destino = P12_STORAGE_DIR / f"{clave}.p12"
    
    destino.write_bytes(p12_bytes)

    if idsucursal:
        ejecutar_api("""
            UPDATE
                sucursales
            SET 
                p12 = ?
            WHERE 
                idsucursal = ?
        """,(
            f"{clave}.p12",
            idsucursal
        ),
        "none")

    return {
        "filename": destino.name,
        "full_path": f"./assets/p12/{clave}.p12",
        "cert_info": cert_info,
    }