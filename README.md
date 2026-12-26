# air-hisense

App para controlar um ar-condicionado portátil Hisense e acompanhar o tempo de uso e o custo.

## Partes

- `server/`: servidor em Python. Lê o ar uma vez por minuto, grava o histórico em SQLite, envia os comandos, cuida do desligamento automático e entrega o app.
- `web/`: app em React com Vite, instalável na Tela de Início.
- `scripts/`: usados para conhecer o aparelho. `explorar_ar.py` só lê. `testar_comandos.py` envia comandos, um por vez, depois da confirmação.

O consumo é estimado pela potência da etiqueta, porque este modelo não informa quanto gasta.

## Instalar

Precisa de Docker, de uma conta do ConnectLife com e-mail e senha e de um proxy com HTTPS que já rode em Docker na mesma máquina, como o Caddy.

```
git clone https://github.com/moraesrayanne/air-hisense.git
cd air-hisense
./configurar.sh
docker compose up -d --build
docker compose exec server python -m air password
```

O último comando cria a senha do app. A conta, os cômodos e a rede ficam em `conta.env` e `.env`, fora do git.

O container não abre portas na máquina. O proxy chega nele pela rede escolhida, no endereço `air-hisense:8000`.

Se o proxy for um Caddy de outro projeto do Docker Compose, num serviço chamado `caddy`, este comando faz ele atender também o endereço do app, sem mudar nada nos arquivos do outro projeto:

```
./proxy/publicar.sh ar.exemplo.com nome-do-container-do-caddy
```

Rode de novo depois de cada atualização do outro projeto, porque ela recria o Caddy sem o app. Para voltar atrás, use `--desfazer` no lugar do endereço. Num Caddy próprio, basta copiar o bloco de `proxy/Caddyfile`.

## Dia a dia

| Para | Comando |
| --- | --- |
| Ver o que acontece | `docker compose logs -f` |
| Ver os últimos usos | `docker compose exec server python -m air status` |
| Trocar a senha do app | `docker compose exec server python -m air password` |
| Atualizar | `git pull && docker compose up -d --build` |
| Parar | `docker compose down` |

O histórico fica no volume `air-hisense_data`, com uma cópia por dia dos últimos 14 dias em `/data/backups`. **Nunca use `docker compose down -v`**, porque isso apaga tudo, inclusive as cópias.

## Desenvolver

```
cd server
python -m pip install -r requirements.txt
python -m unittest discover -s tests -t .
```

```
cd web
npm install
npm run dev
```

Usa a biblioteca não oficial [connectlife](https://github.com/oyvindwe/connectlife). Este projeto não tem ligação com a Hisense.
