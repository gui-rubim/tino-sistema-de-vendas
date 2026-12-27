"""Transforma "até sexta" em data. Só quando dá para ter certeza; senão, a pessoa escolhe."""

import re
from datetime import date, timedelta

from app.conferencia import palavras

_DIAS = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]
_ABREVIADOS = {dia[:3]: dia for dia in _DIAS}


def data_pedida(texto: str, recebida: date) -> date | None:
    escritas = [_ABREVIADOS.get(palavra, palavra) for palavra in palavras(texto)]
    achadas: set[date | None] = set()
    if "hoje" in escritas:
        achadas.add(recebida)
    if "amanha" in escritas:
        achadas.add(recebida + timedelta(days=2 if "depois" in escritas else 1))
    for dia in set(escritas) & set(_DIAS):
        faltam = (_DIAS.index(dia) - recebida.weekday()) % 7
        if {"semana", "vem"} <= set(escritas):
            # "Quarta da semana que vem" conta a partir da próxima segunda.
            segunda = recebida + timedelta(days=7 - recebida.weekday())
            achadas.add(segunda + timedelta(days=_DIAS.index(dia)))
            continue
        # "Sexta" dito na própria sexta, ou "sexta que vem": pode ser esta ou a outra.
        achadas.add(recebida + timedelta(days=faltam) if faltam and "vem" not in escritas else None)

    data = re.search(r"(?<!\d)(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{4}|\d{2}))?(?!\d)", texto)
    if data:
        dia_, mes, ano = int(data[1]), int(data[2]), data[3]
        achadas.add(
            _montar(dia_, mes, int(ano) % 100 + 2000, recebida)
            if ano
            else _montar(dia_, mes, recebida.year, recebida)
            or _montar(dia_, mes, recebida.year + 1, recebida)
        )
    elif numero := re.search(r"\bdia (\d{1,2})\b", " ".join(escritas)):
        depois = recebida.month % 12 + 1
        achadas.add(
            _montar(int(numero[1]), recebida.month, recebida.year, recebida)
            or _montar(int(numero[1]), depois, recebida.year + (depois == 1), recebida)
        )
    return achadas.pop() if len(achadas) == 1 else None


def _montar(dia: int, mes: int, ano: int, recebida: date) -> date | None:
    """Vazio se a data não existe ou já passou."""
    try:
        montada = date(ano, mes, dia)
    except ValueError:
        return None
    return montada if montada >= recebida else None
