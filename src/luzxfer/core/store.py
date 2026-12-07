"""Almacen en SQLite.

Es lo que permite cerrar la sesion, volver al dia siguiente y seguir donde
ibas, y lo que hace posible generar el reporte al final sin haber copiado
capturas a mano. Sin esto la herramienta seria un visor de trafico volatil.

Se usa sqlite3 de la stdlib a proposito: cero dependencias nativas, que es
lo que mantiene el proyecto instalable en Termux.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import time
from collections.abc import Callable
from pathlib import Path

from .models import Finding, Flow, Request, Response

ESQUEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS flows (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    started       REAL    NOT NULL,
    duration_ms   INTEGER NOT NULL DEFAULT 0,
    source        TEXT    NOT NULL DEFAULT 'proxy',
    method        TEXT    NOT NULL,
    url           TEXT    NOT NULL,
    host          TEXT    NOT NULL,
    path          TEXT    NOT NULL,
    req_version   TEXT    NOT NULL DEFAULT 'HTTP/1.1',
    req_headers   TEXT    NOT NULL DEFAULT '[]',
    req_body      BLOB,
    status        INTEGER,
    reason        TEXT    NOT NULL DEFAULT '',
    resp_version  TEXT    NOT NULL DEFAULT 'HTTP/1.1',
    resp_headers  TEXT    NOT NULL DEFAULT '[]',
    resp_body     BLOB,
    content_type  TEXT    NOT NULL DEFAULT '',
    size          INTEGER NOT NULL DEFAULT 0,
    note          TEXT    NOT NULL DEFAULT '',
    marked        INTEGER NOT NULL DEFAULT 0,
    error         TEXT    NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS ix_flows_started ON flows(started DESC);
CREATE INDEX IF NOT EXISTS ix_flows_host    ON flows(host);
CREATE INDEX IF NOT EXISTS ix_flows_status  ON flows(status);

CREATE TABLE IF NOT EXISTS findings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    created       REAL    NOT NULL,
    kind          TEXT    NOT NULL,
    detail        TEXT    NOT NULL,
    url           TEXT    NOT NULL,
    flow_ids      TEXT    NOT NULL DEFAULT '[]',
    wstg          TEXT    NOT NULL DEFAULT '[]',
    severity      TEXT    NOT NULL DEFAULT '',
    cvss_vector   TEXT    NOT NULL DEFAULT '',
    justification TEXT    NOT NULL DEFAULT '',
    confirmed     INTEGER NOT NULL DEFAULT 0,
    extra         TEXT    NOT NULL DEFAULT '{}',
    veces         INTEGER NOT NULL DEFAULT 1,
    UNIQUE(kind, detail, url)
);

CREATE TABLE IF NOT EXISTS meta (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);

-- Los ataques del Intruder van en sus propias tablas y NO en flows. Un
-- ataque suelta facil diez mil peticiones: en el historial lo volverian
-- inservible para lo que es, y el detector correria sobre las diez mil
-- generando miles de candidatos basura. Lo que valga se promueve a mano.
CREATE TABLE IF NOT EXISTS ataques (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    creado    REAL    NOT NULL,
    modo      TEXT    NOT NULL,
    host      TEXT    NOT NULL,
    plantilla TEXT    NOT NULL,          -- la peticion cruda, con marcadores
    total     INTEGER NOT NULL DEFAULT 0,
    enviadas  INTEGER NOT NULL DEFAULT 0,
    abortado  INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS resultados (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    ataque_id INTEGER NOT NULL,
    n         INTEGER NOT NULL,
    payloads  TEXT    NOT NULL DEFAULT '[]',
    status    INTEGER,
    largo     INTEGER NOT NULL DEFAULT 0,
    ms        INTEGER NOT NULL DEFAULT 0,
    error     TEXT    NOT NULL DEFAULT '',
    grep      TEXT    NOT NULL DEFAULT '[]'
);

CREATE INDEX IF NOT EXISTS ix_res_ataque ON resultados(ataque_id);
CREATE INDEX IF NOT EXISTS ix_res_largo  ON resultados(ataque_id, largo);

-- Los estados de cobertura WSTG que pone una persona a mano. Los que
-- salen de la evidencia no se guardan: se recalculan de los hallazgos,
-- porque guardarlos seria tener dos verdades que pueden discrepar.
-- Las pestañas del repeater. La respuesta no se copia: `flujo_id` apunta
-- al ultimo envio, que ya esta en el historial.
CREATE TABLE IF NOT EXISTS repeticiones (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    creado REAL    NOT NULL,
    titulo TEXT    NOT NULL DEFAULT '',
    crudo  TEXT    NOT NULL,
    tls    INTEGER NOT NULL DEFAULT 0,
    flujo_id INTEGER
);

CREATE TABLE IF NOT EXISTS cobertura (
    wstg   TEXT PRIMARY KEY,
    estado TEXT NOT NULL
);
"""


def _cab(texto: str) -> list[tuple[str, str]]:
    return [(k, v) for k, v in json.loads(texto)]


class Store:
    def __init__(self, ruta: str | Path = ":memory:", *, timeout: float = 5.0):
        """`timeout` son los segundos que se espera a que se libere un
        bloqueo antes de fallar. Importa porque add_flow() se llama desde
        el bucle de la interfaz: si otra instancia tiene la sesion tomada,
        ese tiempo es interfaz congelada."""
        self.ruta = str(ruta)
        if self.ruta != ":memory:":
            p = Path(self.ruta)
            p.parent.mkdir(parents=True, exist_ok=True)
            try:
                # antes de que SQLite lo cree: con -d puede estar en una
                # carpeta que leen otros, y -wal y -shm copian sus permisos
                p.touch(mode=0o600)
                p.chmod(0o600)
            except OSError:
                pass                    # solo lectura, o sin permisos POSIX
        # check_same_thread=False + lock: el motor escribe desde hilos y la
        # TUI lee desde el bucle de asyncio.
        self._con = sqlite3.connect(self.ruta, check_same_thread=False, timeout=timeout)
        self._con.row_factory = sqlite3.Row
        self._lock = threading.RLock()
        with self._lock:
            self._con.executescript(ESQUEMA)
            self._migrar()
            self._con.commit()

    def _migrar(self) -> None:
        """Columnas que las sesiones guardadas con otra version no tienen."""
        for tabla, columna, tipo in (
                ("repeticiones", "flujo_id", "INTEGER"),
                ("findings", "veces", "INTEGER NOT NULL DEFAULT 1")):
            hay = {f["name"] for f in self._con.execute(f"PRAGMA table_info({tabla})")}
            if columna not in hay:
                self._con.execute(f"ALTER TABLE {tabla} ADD COLUMN {columna} {tipo}")

    def close(self) -> None:
        with self._lock:
            self._con.close()

    # ------------------------------------------------------------------
    def add_flow(self, flow: Flow) -> int:
        r, p = flow.request, flow.response
        with self._lock:
            cur = self._con.execute(
                "INSERT INTO flows (started, duration_ms, source, method, url, host, path,"
                " req_version, req_headers, req_body, status, reason, resp_version,"
                " resp_headers, resp_body, content_type, size, note, marked, error)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (
                    flow.started, flow.duration_ms, flow.source,
                    r.method, r.url, r.host, r.path,
                    r.http_version, json.dumps(r.headers), r.body,
                    p.status if p else None,
                    p.reason if p else "",
                    p.http_version if p else "HTTP/1.1",
                    json.dumps(p.headers) if p else "[]",
                    p.body if p else None,
                    p.content_type if p else "",
                    len(p.body) if p else 0,
                    flow.note, int(flow.marked), flow.error,
                ),
            )
            self._con.commit()
            flow.id = int(cur.lastrowid)
            return flow.id

    def get_flow(self, fid: int) -> Flow | None:
        with self._lock:
            fila = self._con.execute("SELECT * FROM flows WHERE id=?", (fid,)).fetchone()
        return self._fila_a_flow(fila) if fila else None

    @staticmethod
    def _where(
        texto: str = "",
        metodo: str = "",
        estado: str = "",
        solo_marcados: bool = False,
        interesa: Callable[[str], bool] | None = None,
    ) -> tuple[str, list[object]]:
        """El WHERE que comparten list_flows y count_flows.

        Uno solo a proposito. Dos constructores de filtro que se separen
        con el tiempo es exactamente como vuelve un contador que no cuadra
        con lo que la tabla muestra, y ese desacuerdo es peor que no tener
        contador: el analista cree que vio todo.
        """
        sql = ["WHERE 1=1"]
        args: list[object] = []
        if interesa is not None:
            sql.append("AND interesa(url)")
        if texto:
            sql.append("AND url LIKE ?")
            args.append(f"%{texto}%")
        if metodo:
            sql.append("AND method = ?")
            args.append(metodo.upper())
        if estado:
            if estado.endswith("xx") and estado[0].isdigit():
                lo = int(estado[0]) * 100
                sql.append("AND status >= ? AND status < ?")
                args += [lo, lo + 100]
            elif estado.isdigit():
                sql.append("AND status = ?")
                args.append(int(estado))
        if solo_marcados:
            sql.append("AND marked = 1")
        return " ".join(sql), args

    def list_flows(
        self,
        *,
        texto: str = "",
        metodo: str = "",
        estado: str = "",
        solo_marcados: bool = False,
        limite: int = 1000,
        ascendente: bool = False,
        interesa: Callable[[str], bool] | None = None,
    ) -> list[Flow]:
        """Lista para la tabla. Los filtros son los que se usan de verdad:
        texto en la URL, metodo, familia de codigo de estado.

        `interesa(url)` filtra DENTRO de la consulta, antes del limite.
        Filtrar despues ensenaba 500 flujos del objetivo habiendo 2000: el
        ruido se comia el cupo.
        """
        donde, args = self._where(texto, metodo, estado, solo_marcados, interesa)
        with self._lock:
            self._registrar(interesa)
            filas = self._con.execute(
                f"SELECT * FROM flows {donde} ORDER BY id DESC LIMIT ?",
                [*args, limite],
            ).fetchall()
        flujos = [self._fila_a_flow(f) for f in filas]
        # siempre se toman los N mas recientes; ascendente solo cambia el orden
        return flujos[::-1] if ascendente else flujos

    def buscar(
        self,
        texto: str,
        *,
        limite: int = 1000,
        ascendente: bool = False,
        interesa: Callable[[str], bool] | None = None,
    ) -> list[Flow]:
        """Los flujos donde aparece ese texto, en cualquier parte.

        URL, cabeceras y cuerpos, de la peticion y de la respuesta, sin
        distinguir mayusculas.

        NO se puede hacer con un LIKE de SQL, y esa es la razon de que
        esto exista: el cuerpo guardado son los bytes tal como llegaron,
        asi que dentro de un gzip la aguja no esta en claro. Un LIKE
        parecia funcionar y se dejaria fuera casi todo el HTML de un
        objetivo real, en silencio, que es exactamente el fallo que este
        proyecto lleva toda la vida persiguiendo.

        El precio es recorrer y descomprimir en Python. Se acota con
        `limite`, y `contar_busqueda()` dice cuantos hay en total.
        """
        return self._buscar(texto, limite=limite, ascendente=ascendente,
                            interesa=interesa)[0]

    def contar_busqueda(self, texto: str) -> int:
        """Cuantos flujos coinciden, sin el limite de arriba."""
        return self._buscar(texto, limite=None, ascendente=False)[1]

    def _registrar(self, interesa: Callable[[str], bool] | None) -> None:
        if interesa is not None:
            self._con.create_function("interesa", 1, lambda u: int(interesa(u)))

    def _buscar(self, texto: str, *, limite: int | None, ascendente: bool,
                interesa: Callable[[str], bool] | None = None,
                ) -> tuple[list[Flow], int]:
        aguja = texto.strip().lower()
        if not aguja:
            # devolver el historial entero haria pensar que todo coincide
            return [], 0

        donde, args = self._where(interesa=interesa)
        with self._lock:
            self._registrar(interesa)
            filas = self._con.execute(
                f"SELECT * FROM flows {donde} ORDER BY id DESC", args).fetchall()

        salida: list[Flow] = []
        total = 0
        for fila in filas:
            flujo = self._fila_a_flow(fila)
            if not self._coincide_en_todo(flujo, aguja):
                continue
            total += 1
            if limite is None or len(salida) < limite:
                salida.append(flujo)
        return (salida[::-1] if ascendente else salida), total

    @staticmethod
    def _coincide_en_todo(flujo: Flow, aguja: str) -> bool:
        r = flujo.request
        if aguja in r.url.lower():
            return True
        for k, v in r.headers:
            if aguja in k.lower() or aguja in v.lower():
                return True
        if aguja in r.body.decode("utf-8", "replace").lower():
            return True

        p = flujo.response
        if p is None:
            return False
        for k, v in p.headers:
            if aguja in k.lower() or aguja in v.lower():
                return True
        # decoded_body ya aguanta un cuerpo corrupto o binario
        return aguja in p.decoded_body().decode("utf-8", "replace").lower()

    def count_flows(
        self,
        *,
        texto: str = "",
        metodo: str = "",
        estado: str = "",
        solo_marcados: bool = False,
    ) -> int:
        """Cuantos flujos hay. Sin argumentos, el total de la sesion.

        Acepta los mismos filtros que list_flows para poder comparar lo
        que se muestra con lo que hay, que es de donde sale el aviso de
        historial truncado.
        """
        donde, args = self._where(texto, metodo, estado, solo_marcados)
        with self._lock:
            fila = self._con.execute(
                f"SELECT COUNT(*) c FROM flows {donde}", args).fetchone()
        return int(fila["c"])

    def set_mark(self, fid: int, marcado: bool) -> None:
        with self._lock:
            self._con.execute("UPDATE flows SET marked=? WHERE id=?", (int(marcado), fid))
            self._con.commit()

    def set_note(self, fid: int, nota: str) -> None:
        with self._lock:
            self._con.execute("UPDATE flows SET note=? WHERE id=?", (nota, fid))
            self._con.commit()

    def clear_flows(self) -> int:
        """Borra el historial y devuelve cuantos flujos se fueron.

        Se quedan los marcados, los que tienen nota y la peticion de cada
        candidato: sin ella no hay forma de comprobarlo.
        """
        with self._lock:
            evidencia = {i for f in self._con.execute(
                "SELECT flow_ids FROM findings")
                for i in json.loads(f["flow_ids"])}
            borrar = [(f["id"],) for f in self._con.execute(
                "SELECT id FROM flows WHERE marked=0 AND note=''")
                if f["id"] not in evidencia]
            self._con.executemany("DELETE FROM flows WHERE id=?", borrar)
            self._con.commit()
        return len(borrar)

    def hosts(self) -> list[str]:
        with self._lock:
            filas = self._con.execute(
                "SELECT DISTINCT host FROM flows ORDER BY host").fetchall()
        return [f["host"] for f in filas]

    # ------------------------------------------------------------------
    def add_finding(self, hallazgo: Finding) -> int | None:
        """Devuelve el id, o None si ya existia."""
        return hallazgo.id if self.add_findings([hallazgo]) else None

    def add_findings(self, hallazgos: list[Finding]) -> list[Finding]:
        """Guarda candidatos y devuelve los que no se habian visto.

        UNIQUE kind+detail+url es lo que evita el ruido de scanner. Un
        repetido no crea fila, pero suma una vez y, si la peticion que lo
        probaba ya se borro, se queda con la nueva. Al volver, todos llevan
        su id, sus veces y su evidencia.

        En una sola transaccion: esto corre por cada flujo que entra.
        """
        nuevos = []
        with self._lock:
            for h in hallazgos:
                cur = self._con.execute(
                    "INSERT OR IGNORE INTO findings (created, kind, detail, url, flow_ids,"
                    " wstg, severity, cvss_vector, justification, confirmed, extra)"
                    " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (h.created, h.kind, h.detail, h.url, json.dumps(h.flow_ids),
                     json.dumps(h.wstg), h.severity, h.cvss_vector, h.justification,
                     int(h.confirmed), json.dumps(h.extra)))
                if cur.rowcount:
                    h.id = int(cur.lastrowid)
                    nuevos.append(h)
                else:
                    self._repetido(h)
            if hallazgos:
                self._con.commit()
        return nuevos

    def _repetido(self, h: Finding) -> None:
        fila = self._con.execute(
            "SELECT id, veces, flow_ids FROM findings WHERE kind=? AND detail=? AND url=?",
            (h.kind, h.detail, h.url)).fetchone()
        antes = json.loads(fila["flow_ids"])
        viva = antes and self._con.execute(
            "SELECT 1 FROM flows WHERE id=?", (antes[0],)).fetchone()
        h.id, h.veces = fila["id"], fila["veces"] + 1
        h.flow_ids = antes if viva or not h.flow_ids else h.flow_ids
        self._con.execute("UPDATE findings SET veces=?, flow_ids=? WHERE id=?",
                          (h.veces, json.dumps(h.flow_ids), h.id))

    def set_confirmed(self, hid: int, confirmado: bool) -> None:
        """Marca un candidato como hallazgo validado a mano, o lo desmarca.

        Es la frontera que el README promete: lo que el detector senala es
        un candidato, y solo un humano lo convierte en hallazgo.
        """
        with self._lock:
            self._con.execute("UPDATE findings SET confirmed=? WHERE id=?",
                              (int(confirmado), hid))
            self._con.commit()

    def set_evidencia(self, hid: int, flujos: list[int]) -> None:
        with self._lock:
            self._con.execute("UPDATE findings SET flow_ids=? WHERE id=?",
                              (json.dumps(flujos), hid))
            self._con.commit()

    def get_finding(self, hid: int) -> Finding | None:
        with self._lock:
            f = self._con.execute("SELECT * FROM findings WHERE id=?",
                                  (hid,)).fetchone()
        return self._fila_a_finding(f) if f else None

    @staticmethod
    def _fila_a_finding(f) -> Finding:
        return Finding(
            id=f["id"], created=f["created"], kind=f["kind"], detail=f["detail"],
            url=f["url"], flow_ids=json.loads(f["flow_ids"]),
            wstg=json.loads(f["wstg"]), severity=f["severity"],
            cvss_vector=f["cvss_vector"], justification=f["justification"],
            confirmed=bool(f["confirmed"]), extra=json.loads(f["extra"]),
            veces=f["veces"],
        )

    def list_findings(self, *, kind: str = "",
                      solo_confirmados: bool = False) -> list[Finding]:
        sql = "SELECT * FROM findings WHERE 1=1"
        args: list[object] = []
        if kind:
            sql += " AND kind = ?"
            args.append(kind)
        if solo_confirmados:
            sql += " AND confirmed = 1"
        sql += " ORDER BY id DESC"
        with self._lock:
            filas = self._con.execute(sql, args).fetchall()
        return [self._fila_a_finding(f) for f in filas]

    def count_findings(self) -> int:
        with self._lock:
            return int(self._con.execute("SELECT COUNT(*) c FROM findings").fetchone()["c"])

    # ------------------------------------------------- ataques del intruder
    def add_ataque(self, modo: str, host: str, plantilla: str, total: int) -> int:
        with self._lock:
            cur = self._con.execute(
                "INSERT INTO ataques (creado, modo, host, plantilla, total)"
                " VALUES (?,?,?,?,?)",
                (time.time(), modo, host, plantilla, total),
            )
            self._con.commit()
            return int(cur.lastrowid)

    def add_resultado(self, ataque_id: int, r) -> None:
        """Guarda un resultado del Intruder.

        Toma `r` por sus atributos y no por su tipo: asi el almacen no
        importa intruder.py, y la herramienta puede cambiar sin arrastrar
        al almacen detras.
        """
        with self._lock:
            self._con.execute(
                "INSERT INTO resultados (ataque_id, n, payloads, status,"
                " largo, ms, error, grep) VALUES (?,?,?,?,?,?,?,?)",
                (ataque_id, r.n, json.dumps(list(r.payloads)), r.status,
                 r.largo, r.ms, r.error, json.dumps(list(r.grep))),
            )
            self._con.commit()

    def cerrar_ataque(self, ataque_id: int, enviadas: int, abortado: bool) -> None:
        with self._lock:
            self._con.execute(
                "UPDATE ataques SET enviadas=?, abortado=? WHERE id=?",
                (enviadas, int(abortado), ataque_id),
            )
            self._con.commit()

    def list_ataques(self) -> list[dict]:
        with self._lock:
            filas = self._con.execute(
                "SELECT * FROM ataques ORDER BY id DESC").fetchall()
        return [dict(f) for f in filas]

    def count_resultados(self, ataque_id: int) -> int:
        """Cuantos resultados tiene ese ataque, sin el limite de arriba.

        Va en pareja con list_resultados por la misma razon que
        count_flows con list_flows: sin un contador al lado, quien pinte
        la tabla no puede saber que se esta dejando algo fuera, y un
        ataque truncado en silencio es un ataque mal leido.
        """
        with self._lock:
            fila = self._con.execute(
                "SELECT COUNT(*) c FROM resultados WHERE ataque_id=?",
                (ataque_id,)).fetchone()
        return int(fila["c"])

    def list_resultados(self, ataque_id: int, *, limite: int = 10_000) -> list[dict]:
        with self._lock:
            filas = self._con.execute(
                "SELECT * FROM resultados WHERE ataque_id=? ORDER BY n LIMIT ?",
                (ataque_id, limite),
            ).fetchall()
        return [dict(f) for f in filas]

    def borrar_ataque(self, ataque_id: int) -> None:
        """Se lleva el ataque y sus resultados.

        El borrado en cascada va a mano y no con ON DELETE CASCADE porque
        sqlite3 no activa las claves foraneas por defecto, y depender de
        un PRAGMA que alguien puede no poner seria dejar huerfanos.
        """
        with self._lock:
            self._con.execute("DELETE FROM resultados WHERE ataque_id=?", (ataque_id,))
            self._con.execute("DELETE FROM ataques WHERE id=?", (ataque_id,))
            self._con.commit()

    # ---------------------------------------- pestañas del repeater
    def add_repeticion(self, titulo: str, crudo: str, tls: bool) -> int:
        with self._lock:
            cur = self._con.execute(
                "INSERT INTO repeticiones (creado, titulo, crudo, tls)"
                " VALUES (?,?,?,?)", (time.time(), titulo, crudo, int(tls)))
            self._con.commit()
            return int(cur.lastrowid)

    def set_repeticion(self, rid: int, crudo: str) -> None:
        with self._lock:
            self._con.execute("UPDATE repeticiones SET crudo=? WHERE id=?",
                              (crudo, rid))
            self._con.commit()

    def set_respuesta_repeticion(self, rid: int, flujo_id: int) -> None:
        with self._lock:
            self._con.execute("UPDATE repeticiones SET flujo_id=? WHERE id=?",
                              (flujo_id, rid))
            self._con.commit()

    def set_titulo_repeticion(self, rid: int, titulo: str) -> None:
        with self._lock:
            self._con.execute("UPDATE repeticiones SET titulo=? WHERE id=?",
                              (titulo, rid))
            self._con.commit()

    def list_repeticiones(self) -> list[dict]:
        with self._lock:
            filas = self._con.execute(
                "SELECT * FROM repeticiones ORDER BY id").fetchall()
        return [dict(f) for f in filas]

    def borrar_repeticion(self, rid: int) -> None:
        with self._lock:
            self._con.execute("DELETE FROM repeticiones WHERE id=?", (rid,))
            self._con.commit()

    # ------------------------------------------------------- cobertura
    def get_cobertura(self) -> dict[str, str]:
        with self._lock:
            filas = self._con.execute("SELECT wstg, estado FROM cobertura").fetchall()
        return {f["wstg"]: f["estado"] for f in filas}

    def set_cobertura(self, ident: str, estado: str) -> None:
        with self._lock:
            self._con.execute(
                "INSERT INTO cobertura (wstg, estado) VALUES (?,?)"
                " ON CONFLICT(wstg) DO UPDATE SET estado=excluded.estado",
                (ident, estado),
            )
            self._con.commit()

    # ------------------------------------------------------------------
    def get_meta(self, clave: str, defecto: str = "") -> str:
        """Un ajuste guardado con la sesion. Inexistente: `defecto`."""
        with self._lock:
            fila = self._con.execute(
                "SELECT valor FROM meta WHERE clave=?", (clave,)).fetchone()
        return fila["valor"] if fila else defecto

    def set_meta(self, clave: str, valor: str) -> None:
        """Guarda un ajuste. El ON CONFLICT es lo que evita duplicar."""
        with self._lock:
            self._con.execute(
                "INSERT INTO meta (clave, valor) VALUES (?,?)"
                " ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor",
                (clave, valor),
            )
            self._con.commit()

    # ------------------------------------------------------------------
    @staticmethod
    def _fila_a_flow(f: sqlite3.Row) -> Flow:
        req = Request(
            method=f["method"], url=f["url"], http_version=f["req_version"],
            headers=_cab(f["req_headers"]), body=bytes(f["req_body"] or b""),
        )
        resp = None
        if f["status"] is not None:
            resp = Response(
                status=int(f["status"]), reason=f["reason"],
                http_version=f["resp_version"], headers=_cab(f["resp_headers"]),
                body=bytes(f["resp_body"] or b""),
            )
        return Flow(
            id=f["id"], request=req, response=resp, started=f["started"],
            duration_ms=f["duration_ms"], source=f["source"], note=f["note"],
            marked=bool(f["marked"]), error=f["error"],
        )
