"""Color para los cuerpos: JSON, HTML, XML, JavaScript y CSS.

Usa pygments, que ya viene con Textual. Los colores salen de la paleta y no
de un tema de pygments, que traeria los suyos encima de los tuyos.
"""
from __future__ import annotations

from ..core.tools.cuerpo import es_binario
from .paleta import P

# Medido: 60.000 caracteres de JavaScript cuestan unos 80 ms, y esto corre al
# mover el cursor por el historial. Lo que pase de ahi se ve sin color.
LIMITE = 60_000


def _lexer(ctype: str):
    from pygments.lexers import css, data, html, javascript
    c = (ctype or "").lower()
    for marca, clase in (("json", data.JsonLexer), ("html", html.HtmlLexer),
                         ("xml", html.XmlLexer), ("svg", html.XmlLexer),
                         ("javascript", javascript.JavascriptLexer),
                         ("ecmascript", javascript.JavascriptLexer),
                         ("css", css.CssLexer)):
        if marca in c:
            return clase(stripnl=False, ensurenl=False)
    return None


def colorear(texto: str, ctype: str, datos: bytes = b"") -> list[tuple[str, str]]:
    """El cuerpo en trozos (texto, estilo). Lo que no conoce, sin color."""
    lexer = _lexer(ctype) if len(texto) <= LIMITE else None
    if lexer is None or es_binario(ctype, datos):
        return [(texto, P.cuerpo)]
    from pygments.token import Comment, Keyword, Name, Number, String
    estilos = ((Comment, P.tenue), (Name.Tag, P.info), (Name.Attribute, P.claro),
               (Keyword, P.especial), (Number, P.acento), (String, P.bien))
    partes: list[tuple[str, str]] = []
    for tipo, trozo in lexer.get_tokens(texto):
        estilo = next((e for t, e in estilos if tipo in t), P.cuerpo)
        if partes and partes[-1][1] == estilo:
            partes[-1] = (partes[-1][0] + trozo, estilo)
        else:
            partes.append((trozo, estilo))
    return partes
