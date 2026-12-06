"""Nombres de las columnas de un Parquet leyendo SOLO su final (el pie con los metadatos), sin pyarrow.

Para la descarga ligera (en el servidor de descarga no se puede importar pyarrow). El agente, con conexión, lee el esquema de un Parquet
con `pyarrow.parquet.read_schema` sobre una lectura parcial (unos KB del final); sin conexión necesitaba el archivo
entero, y si pasaba del tope de descarga no estaba (J0017, identical_content). Aquí se leen esos mismos bytes y se
sacan los nombres de las columnas de primer nivel, que la descarga guarda en columnas.json: el análisis los toma
de ahí, con y sin conexión. tests/test_integracion_parquet.py comprueba que da lo mismo que pyarrow.

Formato: archivo = "PAR1" … <FileMetaData (Thrift compact)> <longitud, 4 bytes little-endian> "PAR1".
FileMetaData.schema (campo 2) es la lista aplanada (en profundidad) de SchemaElement; el primero es la raíz, con
num_children (campo 5) columnas de primer nivel; el nombre es el campo 4.

Solo biblioteca estándar.
"""
import struct

MAGIA = b"PAR1"
MAX_PIE = 64 * 1024 * 1024          # un pie de más de 64 MB no es razonable: algo va mal


class ParquetIlegible(ValueError):
    pass


def leer_pie(f):
    """Los bytes de FileMetaData de un archivo abierto en binario (con seek desde el final)."""
    f.seek(-8, 2)
    cola = f.read(8)
    if len(cola) != 8 or cola[4:] != MAGIA:
        raise ParquetIlegible("no termina en PAR1")
    n = struct.unpack("<I", cola[:4])[0]
    if not 0 < n <= MAX_PIE:
        raise ParquetIlegible(f"longitud de pie imposible: {n}")
    f.seek(-8 - n, 2)
    pie = f.read(n)
    if len(pie) != n:
        raise ParquetIlegible("pie incompleto")
    return pie


class _Compacto:
    """Lector mínimo del protocolo Thrift compact (lo justo para FileMetaData.schema)."""

    def __init__(self, datos):
        self.d, self.i = datos, 0

    def byte(self):
        if self.i >= len(self.d):
            raise ParquetIlegible("fin inesperado")
        b = self.d[self.i]
        self.i += 1
        return b

    def varint(self):
        r, s = 0, 0
        while True:
            b = self.byte()
            r |= (b & 0x7F) << s
            if not b & 0x80:
                return r
            s += 7
            if s > 70:
                raise ParquetIlegible("varint demasiado largo")

    def zigzag(self):
        n = self.varint()
        return (n >> 1) ^ -(n & 1)

    def binario(self):
        n = self.varint()
        if self.i + n > len(self.d):
            raise ParquetIlegible("binario fuera del pie")
        v = self.d[self.i:self.i + n]
        self.i += n
        return v

    def valor(self, tipo):
        if tipo in (1, 2):                 # bool en un campo: va en el tipo
            return tipo == 1
        if tipo == 3:
            return self.byte()
        if tipo in (4, 5, 6):
            return self.zigzag()
        if tipo == 7:
            self.i += 8
            return None
        if tipo == 8:
            return self.binario()
        if tipo in (9, 10):
            return self.lista()
        if tipo == 11:
            return self.mapa()
        if tipo == 12:
            return self.estructura()
        raise ParquetIlegible(f"tipo Thrift desconocido: {tipo}")

    def lista(self):
        cab = self.byte()
        n, tipo = cab >> 4, cab & 0x0F
        if n == 15:
            n = self.varint()
        if tipo in (1, 2):                 # bool en una lista: un byte por elemento
            return [self.byte() == 1 for _ in range(n)]
        return [self.valor(tipo) for _ in range(n)]

    def mapa(self):
        n = self.varint()
        if n == 0:
            return {}
        tipos = self.byte()
        tk, tv = tipos >> 4, tipos & 0x0F
        return [(self.valor(tk), self.valor(tv)) for _ in range(n)]

    def estructura(self, parar_en=None):
        """{id de campo: valor}. Con parar_en, deja de leer en cuanto tiene ese campo."""
        campos, ultimo = {}, 0
        while True:
            cab = self.byte()
            if cab == 0:
                return campos
            delta, tipo = cab >> 4, cab & 0x0F
            ultimo = ultimo + delta if delta else self.zigzag()
            campos[ultimo] = self.valor(tipo)
            if parar_en is not None and ultimo == parar_en:
                return campos


def nombres_de_primer_nivel(pie):
    """Los nombres de las columnas de primer nivel (en orden) a partir de los bytes de FileMetaData."""
    meta = _Compacto(pie).estructura(parar_en=2)
    esquema = meta.get(2)
    if not esquema:
        raise ParquetIlegible("sin esquema")

    def tam_subarbol(k):
        """Cuántos elementos ocupa el elemento k con todos sus descendientes."""
        total, hijos = 1, esquema[k].get(5) or 0
        j = k + 1
        for _ in range(hijos):
            t = tam_subarbol(j)
            total += t
            j += t
        return total

    nombres, k = [], 1
    for _ in range(esquema[0].get(5) or 0):
        if k >= len(esquema):
            raise ParquetIlegible("esquema incompleto")
        nombres.append(esquema[k][4].decode("utf-8"))
        k += tam_subarbol(k)
    return nombres


def columnas_parquet(f):
    """Lo mismo que el agente: [n for n in pq.read_schema(f).names if not n.startswith("__index_level_")]."""
    return [n for n in nombres_de_primer_nivel(leer_pie(f)) if not n.startswith("__index_level_")]
