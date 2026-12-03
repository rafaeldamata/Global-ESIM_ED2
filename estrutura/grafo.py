"""Grafo não direcionado da rede GlobalSIM, ponderado por latência (ms)."""

from heapq import heappop, heappush
from math import isfinite


class Grafo:
    def __init__(self, vertices=None, arestas=None):
        self.vertices = {}
        self.adjacencias = {}
        for vertice in vertices or []:
            self.adicionar_vertice(vertice)
        for aresta in arestas or []:
            self.adicionar_aresta(aresta["origem"], aresta["destino"], aresta["latencia_ms"])

    def adicionar_vertice(self, vertice):
        codigo = str(vertice["codigo"]).strip().upper()
        self.vertices[codigo] = {**vertice, "codigo": codigo}
        self.adjacencias.setdefault(codigo, {})

    def remover_vertice(self, codigo):
        codigo = str(codigo).strip().upper()
        if codigo not in self.vertices:
            return False
        for vizinho in list(self.adjacencias[codigo]):
            self.adjacencias[vizinho].pop(codigo, None)
        del self.adjacencias[codigo]
        del self.vertices[codigo]
        return True

    def adicionar_aresta(self, origem, destino, latencia_ms):
        origem, destino = str(origem).strip().upper(), str(destino).strip().upper()
        peso = float(latencia_ms)
        if origem == destino or origem not in self.vertices or destino not in self.vertices:
            raise ValueError("A aresta deve conectar dois países distintos cadastrados no grafo.")
        if not isfinite(peso) or peso <= 0:
            raise ValueError("A latência deve ser um número positivo e finito.")
        if destino in self.adjacencias[origem]:
            raise ValueError(f"Já existe uma conexão entre {origem} e {destino}.")
        self.adjacencias[origem][destino] = peso
        self.adjacencias[destino][origem] = peso

    def bfs(self, origem):
        ordem, _, _ = self.bfs_com_passos(origem)
        return ordem

    def bfs_com_arestas(self, origem):
        ordem, arestas_percurso, _ = self.bfs_com_passos(origem)
        return ordem, arestas_percurso

    def bfs_com_passos(self, origem):
        origem = str(origem).strip().upper()
        if origem not in self.vertices:
            return [], [], []
        fila, visitados, descobertos, ordem, arestas_percurso = [origem], {origem}, [origem], [], []
        passos = [{
            "acao": f"Inicia a busca e enfileira {origem}.",
            "estrutura": list(fila),
            "visitados": list(descobertos),
        }]
        while fila:
            atual = fila.pop(0)
            ordem.append(atual)
            passos.append({
                "acao": f"Desenfileira {atual} e visita o vértice.",
                "estrutura": list(fila),
                "visitados": list(ordem),
            })
            for vizinho in sorted(self.adjacencias[atual]):
                if vizinho not in visitados:
                    visitados.add(vizinho)
                    descobertos.append(vizinho)
                    fila.append(vizinho)
                    arestas_percurso.append({"origem": atual, "destino": vizinho})
                    acao = f"Descobre {vizinho} por {atual} e enfileira."
                else:
                    acao = f"Ignora {vizinho}: já foi descoberto."
                passos.append({
                    "acao": acao,
                    "estrutura": list(fila),
                    "visitados": list(descobertos),
                })
        return ordem, arestas_percurso, passos

    def dfs(self, origem):
        ordem, _, _ = self.dfs_com_passos(origem)
        return ordem

    def dfs_com_arestas(self, origem):
        ordem, arestas_percurso, _ = self.dfs_com_passos(origem)
        return ordem, arestas_percurso

    def dfs_com_passos(self, origem):
        origem = str(origem).strip().upper()
        if origem not in self.vertices:
            return [], [], []
        pilha, visitados, ordem, arestas_percurso = [(origem, None)], set(), [], []
        passos = [{
            "acao": f"Inicia a busca e empilha {origem}.",
            "estrutura": [origem],
            "visitados": [],
        }]
        while pilha:
            atual, anterior = pilha.pop()
            if atual in visitados:
                passos.append({
                    "acao": f"Retira {atual} do topo, mas ignora: já foi visitado.",
                    "estrutura": [codigo for codigo, _ in pilha],
                    "visitados": list(ordem),
                })
                continue
            visitados.add(atual)
            ordem.append(atual)
            if anterior is not None:
                arestas_percurso.append({"origem": anterior, "destino": atual})
            passos.append({
                "acao": f"Retira {atual} do topo e visita o vértice.",
                "estrutura": [codigo for codigo, _ in pilha],
                "visitados": list(ordem),
            })
            for vizinho in sorted(self.adjacencias[atual], reverse=True):
                pilha.append((vizinho, atual))
                passos.append({
                    "acao": f"Empilha {vizinho}, vizinho de {atual}.",
                    "estrutura": [codigo for codigo, _ in pilha],
                    "visitados": list(ordem),
                })
        return ordem, arestas_percurso, passos

    def dijkstra(self, origem, destino):
        origem, destino = str(origem).strip().upper(), str(destino).strip().upper()
        if origem not in self.vertices or destino not in self.vertices:
            return None
        distancias, anteriores = {origem: 0.0}, {}
        heap = [(0.0, origem)]
        while heap:
            distancia, atual = heappop(heap)
            if distancia != distancias.get(atual):
                continue
            if atual == destino:
                break
            for vizinho, peso in self.adjacencias[atual].items():
                candidata = distancia + peso
                if candidata < distancias.get(vizinho, float("inf")):
                    distancias[vizinho] = candidata
                    anteriores[vizinho] = atual
                    heappush(heap, (candidata, vizinho))
        if destino not in distancias:
            return None
        caminho, atual = [], destino
        while atual != origem:
            caminho.append(atual)
            atual = anteriores[atual]
        caminho.append(origem)
        caminho.reverse()
        return {"caminho": caminho, "latencia_ms": distancias[destino]}

    def listar_arestas(self):
        arestas = []
        for origem in sorted(self.adjacencias):
            for destino, peso in sorted(self.adjacencias[origem].items()):
                if origem < destino:
                    arestas.append({"origem": origem, "destino": destino, "latencia_ms": peso})
        return arestas

    def serializar(self):
        return {"vertices": list(self.vertices.values()), "arestas": self.listar_arestas()}

    def sincronizar_paises(self, paises):
        codigos = {str(p["codigo"]).strip().upper() for p in paises}
        for codigo in set(self.vertices) - codigos:
            self.remover_vertice(codigo)
        por_codigo = {str(p["codigo"]).strip().upper(): p for p in paises}
        for codigo, pais in por_codigo.items():
            dados = {**self.vertices.get(codigo, {}), **pais, "codigo": codigo}
            self.adicionar_vertice(dados)
