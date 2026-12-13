
import asyncio
import uuid
from datetime import datetime, timezone

from modules.db import ejecutar


class MirrorManager:

    def __init__(self):

        self.connections = {}
        self.pending = {}
        self.mirror_info = {}

    # =====================================================
    # LOG
    # =====================================================

    def log(self, evento, ws_server_id=None, detalle=None):

        hora = datetime.now().strftime("%H:%M:%S")

        print(
            f"[MIRROR][{hora}] "
            f"[{ws_server_id or '-'}] "
            f"{evento}"
            f"{' -> ' + str(detalle) if detalle is not None else ''}"
        )

    # =====================================================
    # VALIDAR MIRROR
    # =====================================================

    def validar_mirror(self, mirror):

        mirror = str(mirror or "").strip()

        if not mirror:
            return {
                "ok": False,
                "msg": "Mirror requerido"
            }

        row_mirror = ejecutar("""
            SELECT
                id,
                ws_server_id,
                activo
            FROM ws_sucursales
            WHERE alias = %s
            LIMIT 1
        """, (mirror,), "one")

        if not row_mirror:
            return {
                "ok": False,
                "msg": "Mirror no existe"
            }

        if row_mirror["activo"] != 1:
            return {
                "ok": False,
                "msg": "Mirror inactivo"
            }

        ws_server_id = row_mirror["ws_server_id"]

        if not self.exists(ws_server_id):
            return {
                "ok": False,
                "msg": "Mirror offline"
            }

        return {
            "ok": True,
            "ws_server_id": ws_server_id
        }

    # =====================================================
    # REGISTER
    # =====================================================

    async def register(self, ws_server_id, websocket):

        # Si ya existía, se reemplaza la conexión anterior.
        self.connections[ws_server_id] = websocket

        self.mirror_info[ws_server_id] = {
            "connected": True,
            "connected_at": datetime.now(timezone.utc).isoformat(),
            "last_activity": datetime.now(timezone.utc).isoformat(),
            "requests": 0,
            "responses": 0,
            "errors": 0
        }

        self.log("CONECTADO", ws_server_id)

    # =====================================================
    # REMOVE
    # =====================================================

    async def remove(self, ws_server_id, websocket=None):

        actual = self.connections.get(ws_server_id)

        # Evita que una conexión antigua elimine una nueva.
        if actual is not None and (
            websocket is None or actual is websocket
        ):

            del self.connections[ws_server_id]

            info = self.mirror_info.get(ws_server_id)

            if info:
                info["connected"] = False
                info["disconnected_at"] = (
                    datetime.now(timezone.utc).isoformat()
                )

            self.log("DESCONECTADO", ws_server_id)

    # =====================================================
    # EXISTS
    # =====================================================

    def exists(self, ws_server_id):

        return ws_server_id in self.connections

    # =====================================================
    # MONITOR DE MIRRORS
    # =====================================================

    def status(self):

        mirrors = []

        for ws_server_id, info in self.mirror_info.items():

            mirrors.append({
                "ws_server_id": ws_server_id,
                **info
            })

        return {
            "total": len(mirrors),
            "online": sum(
                1 for m in mirrors if m["connected"]
            ),
            "offline": sum(
                1 for m in mirrors if not m["connected"]
            ),
            "mirrors": mirrors
        }

    # =====================================================
    # HANDLE MESSAGE
    # =====================================================

    async def handle_message(self, data):

        msg_type = data.get("type")

        if msg_type != "action_response":
            self.log(
                "MENSAJE DESCONOCIDO",
                detalle=msg_type
            )
            return

        request_id = data.get("request_id")

        if not request_id:
            self.log("RESPUESTA SIN REQUEST_ID")
            return

        future = self.pending.get(request_id)

        if future and not future.done():

            future.set_result(data)

            self.log(
                "RESPUESTA RECIBIDA",
                detalle=request_id
            )

            return

        self.log(
            "RESPUESTA SIN SOLICITUD PENDIENTE",
            detalle=request_id
        )

    # =====================================================
    # SEND API LOCAL
    # =====================================================

    async def send_api(
        self,
        ws_server_id,
        endpoint,
        body=None,
        headers=None,
        method="POST",
        timeout=15
    ):

        body = dict(body or {})
        headers = dict(headers or {})

        headers.pop("x-mirror", None)
        headers["x-from-mirror"] = "1"

        return await self._send_request(
            ws_server_id,
            {
                "type": "mirror_api",
                "endpoint": endpoint,
                "method": method,
                "headers": headers,
                "body": body
            },
            timeout
        )

    # =====================================================
    # SEND RPC
    # =====================================================

    async def send_rpc(
        self,
        ws_server_id,
        action,
        payload=None,
        timeout=15
    ):

        return await self._send_request(
            ws_server_id,
            {
                "type": "rpc",
                "action": action,
                "payload": payload or {}
            },
            timeout
        )

    # =====================================================
    # SEND REQUEST
    # =====================================================

    async def _send_request(
        self,
        ws_server_id,
        message,
        timeout=15
    ):

        websocket = self.connections.get(ws_server_id)

        if not websocket:

            self.log("ERROR MIRROR OFFLINE", ws_server_id)

            raise Exception("Mirror offline")

        request_id = str(uuid.uuid4())

        message["request_id"] = request_id

        loop = asyncio.get_running_loop()
        future = loop.create_future()

        self.pending[request_id] = future

        info = self.mirror_info.get(ws_server_id)

        if info:
            info["requests"] += 1
            info["last_activity"] = (
                datetime.now(timezone.utc).isoformat()
            )

        self.log(
            "ENVIANDO SOLICITUD",
            ws_server_id,
            f"{message.get('type')} | {request_id}"
        )

        try:

            await websocket.send_json(message)

            self.log(
                "SOLICITUD ENVIADA",
                ws_server_id,
                request_id
            )

            response = await asyncio.wait_for(
                future,
                timeout=timeout
            )

            if info:
                info["responses"] += 1

            return response

        except asyncio.TimeoutError:

            if info:
                info["errors"] += 1

            self.log(
                "TIMEOUT",
                ws_server_id,
                request_id
            )

            raise Exception(
                f"Mirror timeout: {ws_server_id}"
            )

        except Exception as e:

            if info:
                info["errors"] += 1

            self.log(
                "ERROR SOLICITUD",
                ws_server_id,
                str(e)
            )

            raise

        finally:

            self.pending.pop(request_id, None)


mirror_manager = MirrorManager()
