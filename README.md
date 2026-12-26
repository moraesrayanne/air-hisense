# air-hisense

App para controlar um ar-condicionado portátil Hisense e acompanhar o tempo de uso e o custo.

Em fase de planejamento. Por enquanto, o repositório tem só os scripts usados para conhecer o aparelho:

| Script | O que faz |
| --- | --- |
| `scripts/explorar_ar.py` | Lê as propriedades e o consumo informados pela nuvem. Não envia comandos. |
| `scripts/testar_comandos.py` | Testa bipe, silencioso e resfriamento rápido. Envia comandos, um por vez, só depois da confirmação. |

## Como rodar

Precisa de Python 3.11 ou mais novo e de uma conta do ConnectLife com e-mail e senha.

```
python -m pip install connectlife==0.16.0
python scripts/explorar_ar.py
```

O login é digitado na hora e não é salvo. Os arquivos `resultado-*.json` podem ter identificadores do aparelho e ficam fora do git.

Usa a biblioteca não oficial [connectlife](https://github.com/oyvindwe/connectlife). Este projeto não tem ligação com a Hisense.
