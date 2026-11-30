# 🌍 GlobalSIM - Serviço Internacional de Internet por eSIM

Projeto prático desenvolvido para a disciplina de Estruturas de Dados II do curso de Bacharelado em Sistemas de Informação da UNEB - DCET/I.

O GlobalSIM é uma aplicação Web em Python/Flask para administrar países atendidos, clientes e eSIMs de uma rede internacional simulada, com o objetivo de aplicar na prática as estruturas de dados estudadas na disciplina.

**Professora:** Maria Inés Restovic

**Equipe:**
- Victor César do Rosário Calheiros
- Rafael Fernandes Da Mata

---

## 🚀 Como Executar o Projeto

1. Clone o repositório para a sua máquina:

   ```bash
   git clone https://github.com/rafaeldamata/Global-ESIM_ED2.git
   cd Global-ESIM_ED2
   ```

2. Crie e ative um ambiente virtual (comandos para Windows / Git Bash):

   ```bash
   python -m venv venv
   source venv/Scripts/activate
   ```

3. Instale as dependências necessárias:

   ```bash
   pip install Flask
   ```

4. Execute o servidor da aplicação:

   ```bash
   python app.py
   ```

5. Acesse o sistema pelo navegador:

   `http://127.0.0.1:5000`

---

## 🧠 Estruturas de Dados Implementadas

Nesta primeira etapa, o foco foi a implementação do gerenciamento de Países Atendidos utilizando uma **Tabela Hash** construída do zero, garantindo a separação total entre a lógica da estrutura de dados e as rotas Web do Flask.

- **Mecanismo da Tabela Hash:** Foi criada a classe `TabelaHash`, onde a chave de espalhamento (hash) é a abreviação do país (código de duas letras). O cálculo de posição foi projetado de forma determinística, somando os valores ASCII dos caracteres para garantir a estabilidade do índice de memória durante as execuções. O tratamento de colisões é feito por meio de encadeamento direto (listas internas).

- **Persistência de Dados:** Os dados são persistidos em um arquivo `paises.json`. Durante a inicialização do Flask, o arquivo é lido e os registros são carregados em memória para a Tabela Hash. Todas as operações de busca, alteração e remoção manipulam exclusivamente a estrutura de dados em memória, refletindo o estado atualizado no arquivo JSON posteriormente, sem utilizar bibliotecas prontas como mecanismo principal de busca.

---

## 🌐 Etapa 3 — Grafo e integração final

A rede é um grafo não direcionado, persistido em `arquivos/rede.json`. Os vértices identificam países por código e guardam coordenadas para o mapa; as arestas guardam latência simulada positiva em milissegundos. A classe `Grafo` em `estrutura/grafo.py` implementa BFS, DFS e Dijkstra sem delegar esses algoritmos a uma biblioteca externa.

A página `/rede` apresenta os vértices e as arestas no mapa Leaflet. Nela é possível cadastrar conexões entre países existentes na Tabela Hash, informar a latência simulada, executar BFS/DFS e calcular uma rota de menor latência com Dijkstra escolhendo origem e destino. As novas conexões são persistidas pela aplicação em `rede.json`. Ao cadastrar um país novo, latitude e longitude são opcionais; informe ambas para que o marcador e as arestas dele apareçam no mapa. A consulta integrada usa `ultimo_pais` como origem, valida o destino na Tabela Hash, recupera o cliente pela Árvore B, apresenta o pacote e calcula a rota de menor latência. A rota aparece destacada no mapa da consulta.

## ⭐ Diferencial da equipe: heurística antifraude com topologia

Na consulta, uma troca de país em menos de duas horas que exija atravessar duas ou mais conexões da rede é sinalizada como suspeita e o eSIM é bloqueado para revisão. A regra usa a quantidade de arestas do caminho calculado no grafo; a latência simulada continua servindo apenas para escolher o menor caminho.

Essa é uma heurística didática baseada na topologia, não uma estimativa de tempo de viagem. Os limites são parâmetros do cenário simulado e devem ser explicados na apresentação. A proposta de diferencial deve estar alinhada com a aprovação da professora.
