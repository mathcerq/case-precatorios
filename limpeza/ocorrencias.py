"""Destino de cada linha de entrada. Nada é ignorado em silêncio."""

from dataclasses import dataclass

from .leitura import Registro

ACEITO = "aceito"          # entrou na base como veio
CORRIGIDO = "corrigido"    # entrou na base com algum campo convertido (o motivo diz qual)
DESCARTADO = "descartado"  # não entra e não precisa de revisão (ex.: duplicata)
DUVIDA = "duvida"          # não entra; precisa de revisão humana

DESTINOS = (ACEITO, CORRIGIDO, DESCARTADO, DUVIDA)


@dataclass
class Ocorrencia:
    arquivo: str
    linha: int
    posicao: int    # número do registro no arquivo
    chave: str      # número do processo ou evento_id
    destino: str
    motivos: list[str]


class Ocorrencias:
    """Lista de ocorrências que garante um destino por linha."""

    def __init__(self):
        self.itens: list[Ocorrencia] = []
        self._ja_registradas: set[tuple[str, int]] = set()

    def registrar(self, registro: Registro, chave: str, destino: str, motivos: list[str]):
        if destino not in DESTINOS:
            raise ValueError(f"destino desconhecido: {destino}")
        identificador = (registro.arquivo, registro.posicao)
        if identificador in self._ja_registradas:
            raise ValueError(f"{registro.arquivo}:{registro.linha} recebeu dois destinos")
        self._ja_registradas.add(identificador)
        self.itens.append(Ocorrencia(registro.arquivo, registro.linha, registro.posicao,
                                     chave, destino, list(motivos)))

    def conferir(self, registros: list[Registro]):
        """Falha se alguma linha lida ficou sem destino."""
        sem_destino = [
            f"{r.arquivo}:{r.linha}" for r in registros
            if (r.arquivo, r.posicao) not in self._ja_registradas
        ]
        if sem_destino:
            raise AssertionError(f"linhas sem destino: {sem_destino}")

    def do_destino(self, destino: str) -> list[Ocorrencia]:
        return [o for o in self.itens if o.destino == destino]


def decidir_destino(duvidas: list[str], correcoes: list[str]) -> str:
    if duvidas:
        return DUVIDA
    if correcoes:
        return CORRIGIDO
    return ACEITO
