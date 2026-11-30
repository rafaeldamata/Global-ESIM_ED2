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
        origem = str(origem).strip().upper()
        if origem not in self.vertices:
            return []
        fila, visitados, ordem = [origem], {origem}, []
        while fila:
            atual = fila.pop(0)
            ordem.append(atual)
            for vizinho in sorted(self.adjacencias[atual]):
                if vizinho not in visitados:
                    visitados.add(vizinho)
                    fila.append(vizinho)
        return ordem

    def dfs(self, origem):
        origem = str(origem).strip().upper()
        if origem not in self.vertices:
            return []
        pilha, visitados, ordem = [origem], set(), []
        while pilha:
            atual = pilha.pop()
            if atual in visitados:
                continue
            visitados.add(atual)
            ordem.append(atual)
            pilha.extend(sorted(self.adjacencias[atual], reverse=True))
        return ordem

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
