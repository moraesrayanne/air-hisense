# air-hisense

App para controlar um ar-condicionado portátil Hisense e acompanhar o tempo de uso e o custo.

## O que já existe

- **Servidor** (`server/`): lê o ar uma vez por minuto e grava em SQLite cada uso, com tempo ligado, cômodo e custo estimado. Só lê, não envia comandos.
- **Scripts** (`scripts/`): usados para conhecer o aparelho. `explorar_ar.py` só lê. `testar_comandos.py` envia comandos, um por vez, depois da confirmação.

O app em React e o controle do ar ainda não existem.

## Rodar o servidor

Precisa de Docker e de uma conta do ConnectLife com e-mail e senha.

```
git clone https://github.com/moraesrayanne/air-hisense.git
cd air-hisense
./configurar.sh
docker compose up -d --build
```

A conta e os nomes dos cômodos ficam em `conta.env`, fora do git. O container não abre nenhuma porta.

| Para | Comando |
| --- | --- |
| Ver o que acontece | `docker compose logs -f` |
| Ver os últimos usos | `docker compose exec server python -m air status` |
| Trocar o cômodo | `docker compose exec server python -m air room quarto` |
| Atualizar | `git pull && docker compose up -d --build` |
| Parar | `docker compose down` |

O histórico fica no volume `air-hisense_data`. **Nunca use `docker compose down -v`**, porque isso apaga tudo.

## Testes

```
cd server
python -m pip install -r requirements.txt
python -m unittest discover -s tests -t .
```

Usa a biblioteca não oficial [connectlife](https://github.com/oyvindwe/connectlife). Este projeto não tem ligação com a Hisense.
