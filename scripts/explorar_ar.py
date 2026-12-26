"""Explora o ar-condicionado pela nuvem do ConnectLife. SÓ LEITURA: nunca envia comandos.

Instalar:  python -m pip install connectlife==0.16.0
Rodar:     python explorar_ar.py

O login é digitado aqui, no seu computador, e não é salvo em lugar nenhum.
O resultado fica em resultado-ar.json, sem os identificadores conhecidos do aparelho.
"""

import asyncio
import datetime as dt
import json
import re
from getpass import getpass

import aiohttp
from connectlife.api import (
    ConnectLifeApi,
    LifeConnectAuthError,
    LifeConnectError,
    LifeConnectTermsNotAcceptedError,
)

ARQUIVO = "resultado-ar.json"
INTERVALO = 60  # segundos entre leituras; não diminuir, para não arriscar a conta
LEITURAS_POR_FASE = 4
OCULTO = "<oculto>"

# Chaves que podem trazer dados pessoais ou identificar o aparelho.
CHAVES_PRIVADAS = re.compile(
    r"^(puid|device_?id|wifi_?id|mac(_?addr(ess)?)?|sn|serial(_?(no|number))?|ssid|bssid|ip(_?addr(ess)?)?"
    r"|.*token.*|e_?mail|phone.*|mobile.*|user_?(id|name)|customer_?id|home_?id|room_?(id|name)"
    r"|(device_?)?nick_?name|lat(itude)?|lon(gitude)?|address|city)$",
    re.IGNORECASE,
)

INTERESSE = {
    "t_power": "Ligado",
    "t_work_mode": "Modo",
    "t_temp": "Temperatura pedida",
    "f_temp_in": "Temperatura do cômodo",
    "t_fan_speed": "Ventilação",
    "f_power_display": "Potência (W)",
    "f_electricity": "Corrente",
    "f_ecm": "Corrente em mA?",
    "f_votage": "Tensão",
    "f_voltage": "Tensão",
}
PISTAS_CONSUMO = re.compile(r"power|electr|energy|vol?tage|current|ecm|watt|kwh|compress|freq", re.IGNORECASE)
PISTAS_TIMER = re.compile(r"timer|time|delay|schedule|appoint|clock", re.IGNORECASE)

FASES = [
    ("vento_baixo_compressor_ativo", "Modo FRIO, 16 °C, vento BAIXO"),
    ("vento_medio_compressor_ativo", "Modo FRIO, 16 °C, vento MÉDIO"),
    ("vento_alto_compressor_ativo", "Modo FRIO, 16 °C, vento ALTO"),
    ("meta_atingida", "Modo FRIO, 32 °C, vento BAIXO (o compressor deve parar)"),
    ("so_ventilar", "Modo VENTILAR, vento BAIXO"),
]


def ocultar(valor, segredos):
    """Troca identificadores e dados pessoais por <oculto>, em qualquer profundidade."""
    if isinstance(valor, dict):
        return {k: OCULTO if CHAVES_PRIVADAS.match(str(k)) else ocultar(v, segredos) for k, v in valor.items()}
    if isinstance(valor, list):
        return [ocultar(v, segredos) for v in valor]
    if isinstance(valor, str):
        for s in segredos:
            valor = valor.replace(s, OCULTO)
    return valor


def salvar(resultado, segredos):
    with open(ARQUIVO, "w", encoding="utf-8") as f:
        json.dump(ocultar(resultado, segredos), f, indent=2, ensure_ascii=False, default=str)


async def tentar(func, *args, **kwargs):
    """Nem todo aparelho aceita toda consulta: guarda o erro e segue."""
    await asyncio.sleep(1)
    try:
        resposta = await func(*args, **kwargs)
        return getattr(resposta, "raw", resposta)
    except LifeConnectAuthError:
        raise
    except (LifeConnectError, aiohttp.ClientError, TimeoutError) as erro:
        return {"erro": str(erro)}


async def ler(api, puid):
    for ar in await api.get_appliances():
        if ar.puid == puid:
            return {
                "hora": dt.datetime.now().isoformat(timespec="seconds"),
                "online": ar.offline_state == 1,
                "em_cache": ar.status_list_cached,
                "status": dict(ar.status_list),
            }
    raise LifeConnectError("O ar não apareceu na lista de aparelhos.")


def escolher(aparelhos):
    if not aparelhos:
        raise SystemExit("A conta entrou, mas não há nenhum aparelho nela.")
    if len(aparelhos) == 1:
        return aparelhos[0]
    for i, a in enumerate(aparelhos, 1):
        print(f"  {i}. {a.device_nickname} (tipo {a.device_type_code})")
    while True:
        n = input("Qual é o ar? Digite o número: ").strip()
        if n.isdigit() and 1 <= int(n) <= len(aparelhos):
            return aparelhos[int(n) - 1]


def resumo(status):
    print("\nO que mais importa para o app:")
    for chave, nome in INTERESSE.items():
        if chave in status:
            print(f"  {nome}: {status[chave]}  ({chave})")
    for titulo, padrao in (("consumo ou compressor", PISTAS_CONSUMO), ("timer", PISTAS_TIMER)):
        achados = [k for k in sorted(status) if padrao.search(k)]
        print(f"\nPropriedades que podem ser de {titulo}: {', '.join(achados) or 'nenhuma'}")


async def testar_fases(api, puid, resultado, segredos):
    print("\nEm cada fase, ajuste o ar pelo controle remoto e aperte Enter.")
    print("O script só observa. Para parar antes, aperte Ctrl+C: o que já foi lido fica salvo.")
    for i, (nome, instrucao) in enumerate(FASES, 1):
        input(f"\nFase {i} de {len(FASES)}: {instrucao}. Enter quando estiver pronto... ")
        leituras = resultado["fases"][nome] = []
        for n in range(1, LEITURAS_POR_FASE + 1):
            await asyncio.sleep(INTERVALO)
            try:
                leitura = await ler(api, puid)
            except LifeConnectAuthError:
                raise
            except (LifeConnectError, aiohttp.ClientError, TimeoutError) as erro:
                leitura = {"hora": dt.datetime.now().isoformat(timespec="seconds"), "erro": str(erro)}
            leituras.append(leitura)
            salvar(resultado, segredos)
            s = leitura.get("status", {})
            vistos = [f"{k}={s[k]}" for k in ("f_power_display", "f_electricity", "f_temp_in", "t_fan_speed") if k in s]
            print(f"  Leitura {n} de {LEITURAS_POR_FASE}: {', '.join(vistos) or leitura.get('erro', 'sem dados de consumo')}")


async def principal():
    print("Entre com a conta do ConnectLife. A senha não aparece enquanto você digita.")
    api = ConnectLifeApi(input("E-mail: ").strip(), getpass("Senha: "))
    await api.login()
    ar = escolher(await api.get_appliances())
    puid, tipo, modelo = ar.puid, ar.device_type_code, ar.device_feature_code
    segredos = sorted({s for s in (puid, ar.device_id, ar.wifi_id) if s}, key=len, reverse=True)

    hoje = dt.date.today()
    ontem = hoje - dt.timedelta(days=1)
    resultado = {
        "aparelho": {"tipo": tipo, "codigo": modelo, "nome_do_tipo": ar.device_type_name},
        "leitura_inicial": await ler(api, puid),
        "consumo": {},
        "fases": {},
    }
    salvar(resultado, segredos)
    print(f"\nEntrou. Aparelho do tipo {tipo}, código {modelo}. Lendo os dados...")

    periodos = [("hoje", "day", hoje), ("ontem", "day", ontem), ("semana", "week", hoje), ("mes", "month", hoje), ("ano", "year", hoje)]
    for nome, periodo, dia in periodos:
        resultado["consumo"][nome] = await tentar(api.get_air_duct_energy, puid, tipo, modelo, stat_type=periodo, date=dia)
    resultado["consumo"]["por_hora_hoje"] = await tentar(api.get_hour_power, puid, hoje)
    resultado["consumo"]["por_hora_ontem"] = await tentar(api.get_hour_power, puid, ontem)
    resultado["propriedades"] = await tentar(api.get_property_list, tipo, modelo)
    resultado["dados_fixos"] = await tentar(api.query_static_data, puid)
    resultado["dados_do_sistema"] = await tentar(api.query_system_data, puid)
    resultado["autodiagnostico"] = await tentar(api.get_self_check, puid)
    salvar(resultado, segredos)

    resumo(resultado["leitura_inicial"]["status"])
    print("\nConsumo informado pela nuvem:")
    for nome, *_ in periodos:
        dados = resultado["consumo"][nome] or {}
        print(f"  {nome}: {dados.get('electricTotal', 'sem resposta')} kWh")

    minutos = len(FASES) * LEITURAS_POR_FASE * INTERVALO // 60
    if input(f"\nFazer agora o teste de consumo por situação (uns {minutos} minutos)? [s/N] ").strip().lower().startswith("s"):
        await testar_fases(api, puid, resultado, segredos)


if __name__ == "__main__":
    try:
        asyncio.run(principal())
        print(f"\nPronto. O resultado está em {ARQUIVO}. Dê uma olhada antes de enviar.")
    except KeyboardInterrupt:
        print(f"\nParado. O que já foi lido está em {ARQUIVO}.")
    except LifeConnectTermsNotAcceptedError:
        print("\nO ConnectLife quer que você aceite os termos novos. Abra o app dele, aceite e rode de novo.")
    except LifeConnectAuthError as erro:
        print(f"\nO login foi recusado: {erro}\nConfira os dados e espere 5 minutos antes de tentar de novo.")
    except (LifeConnectError, aiohttp.ClientError, TimeoutError) as erro:
        print(f"\nNão deu para falar com o ConnectLife: {erro}")
