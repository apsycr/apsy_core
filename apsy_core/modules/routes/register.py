from fastapi import APIRouter, Request, HTTPException
from modules.services.p12_storage import save_p12
from modules.services.register.addSucursal import addSucursal

router = APIRouter(
    prefix="/register",
    tags=["register"]
)

@router.post("/fe")
async def register_fe(request: Request):
    form = await request.form()

    cedula = str(form.get("cedula") or "").strip()
    pin = str(form.get("pin_criptografica") or "").strip()
    llave = form.get("llave_criptografica")
    facturacion_electronica = int(str(form.get("facturacion_electronica") or 0))
    regimen_codigo = str(form.get("regimen_codigo") or "").strip()

    requiere_p12 = (facturacion_electronica == 1) or (regimen_codigo != "2")

    p12_data = None

    if requiere_p12:
        try:
    
            p12_data = await save_p12(
                identificador=cedula,
                pin_criptografica=pin,
                llave_archivo=llave,
    
            )

        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e))

    empresa = form.get("empresa","")
    fantasia = form.get("fantasia","")

    idsucursal = await addSucursal(
        empresa,
        fantasia,
        cedula,
        
    )

    return {
        "ok": True,
        "p12_path": p12_data["full_path"] if p12_data else "",
        "cert_info": p12_data["cert_info"] if p12_data else None,
    }