from modules.db import get_db

def addSucursal(
        nombre_sucursal,
        nombre_fantasia,
        cedula,
        tipo_contribuyente,
        db_p12_path,
        pin_criptografica,
        usuario_hacienda,
        password_hacienda
):

    try:
        with get_db('db_api') as cur:

            cur.execute(
                """
                INSERT INTO sucursales (nombre,idusuario,pfisico,cedula,logo,encabezado,idtipocliente,p12,pass_n,idsucursal,fastshow,isPrueba,printSale,user_atv.pass_atv,idtiponegocio,sysmod,acces_tkn,rfh_tkn,tkn_time,expiracion,refrescado,codactividad,terminal)
                VALUES (
                    %s, 1, %s, %s, '','', %s, %s, %s,
                    NULL, 0, 0, 1, %s, %s, 1, '',
                    NULL, NULL, NULL, 120, 0, '', 1
                )
                """,
                (
                    nombre_sucursal,
                    nombre_fantasia,
                    cedula,
                    tipo_contribuyente,
                    db_p12_path,
                    pin_criptografica,
                    usuario_hacienda,
                    password_hacienda,
                ),
            )
            
            id_sucursal = cur.lastrowid

            

    except Exception as e:

        return {
            "ok" : False,
            "msj": f"Error Ingresando Sucursal, {e}"
        }


            ## Tablas relacionadas
            #cursor.execute(
            #    "INSERT INTO correos VALUES (NULL, %s, 39, %s)",
            #    (id_sucursal, email),
            #)
            #cursor.execute(
            #    "INSERT INTO telefonos VALUES (NULL, 3, %s, 39, %s, 52)",
            #    (telefono, id_sucursal),
            #)
            #cursor.execute(
            #    "INSERT INTO ubicaciones VALUES (NULL, %s, %s, '0', '0', 39, %s)",
            #    (distritos, direccion, id_sucursal),
            #)
#
            ## Stored Procedure de usuario (valida parámetros y hasheo de clave según tu SP)
            #cursor.execute(
            #    "CALL sp_mantusuarios(1, 0, %s, 2, %s, %s, %s, %s, 0, '', '00:15:00', '23:55:00', %s, 0, 0)",
            #    (usuario, nombre_sucursal, password, cedula, email, id_sucursal),
            #)
#
            ## Tablas de configuración inicial de la sucursal
            #cursor.execute(
            #    "INSERT INTO consecutivos (idsucursal) VALUES (%s)",
            #    (id_sucursal,),
            #)
            #cursor.execute(
            #    "INSERT INTO ajustesfacturapv (idsucursal) VALUES (%s)",
            #    (id_sucursal,),
            #)
            #cursor.execute(
            #    "INSERT INTO ajustesfacturacion (idsucursal) VALUES (%s)",
            #    (id_sucursal,),
            #)
            #cursor.execute(
            #    """
            #    INSERT INTO ajustessucursales
            #    (vid, idsucursal, pv, cbarras, exp_p12, margenes, recibo, punitventa, iniciofact, isivi, pipme)
            #    VALUES (NULL, %s, 1, 0, %s, 0, 0, 0, 0, 1, 'https://fe.logintechcr.com/wsdlServer.php')
            #    """,
            #    (id_sucursal, cert_info["exp_p12"]),
            #)
