"""Testa no ar-condicionado: bipe, silencioso e resfriamento rápido.

ENVIA COMANDOS, mas só depois do seu Enter em cada teste. Nunca liga nem desliga o ar.
Depois de cada teste, volta aos ajustes que estavam antes.

Rodar:  python testar_comandos.py   (usa a biblioteca connectlife==0.16.0, já instalada)
O login é digitado aqui e não é salvo. O resultado fica em resultado-comandos.json.
"""

import asyncio
import json
from getpass import getpass

import aiohttp
from connectlife.api import ConnectLifeApi, LifeConnectAuthError, LifeConnectError

ARQUIVO = "resultado-comandos.json"
ESPERAS = (15, 30)  # segundos até cada leitura depois de um comando
AJUSTES = ("t_work_mode", "t_temp", "t_fan_speed", "t_up_down", "t_sleep", "t_super", "t_fan_mute")
NOMES = {
    "t_work_mode": "modo", "t_temp": "temperatura", "t_fan_speed": "ventilação", "t_up_down": "oscilar",
    "t_sleep": "dormir", "t_super": "resfriamento rápido", "t_fan_mute": "silencioso",
}
ERROS = (LifeConnectError, aiohttp.ClientError, TimeoutError)


async def ler(api, puid):
    for ar in await api.get_appliances():
        if ar.puid == puid:
            return {k: ar.status_list[k] for k in ("t_power", *AJUSTES, "f_temp_in") if k in ar.status_list}
    raise LifeConnectError("O ar não apareceu na lista de aparelhos.")


async def enviar(api, puid, comando):
    """Envia e lê de volta. Devolve a última leitura e o erro, se houver."""
    try:
        await api.update_appliance(puid, {k: str(v) for k, v in comando.items()})
    except LifeConnectAuthError:
        raise
    except ERROS as erro:
        return None, str(erro)
    esperado = {k: v for k, v in comando.items() if k != "t_beep"}  # o ar não informa o bipe de volta
    lido, erro = None, None
    for espera in ESPERAS:
        await asyncio.sleep(espera)
        try:
            lido, erro = await ler(api, puid), None
        except LifeConnectAuthError:
            raise
        except ERROS as e:
            erro = str(e)
            continue
        if all(lido.get(k) == v for k, v in esperado.items()):
            break
    return lido, erro


async def restaurar(api, puid, original):
    """Desfaz só o que mudou. Se o ar foi desligado no meio do teste, não mexe."""
    atual = await ler(api, puid)
    if atual.get("t_power") != 1:
        print("  O ar está desligado, então não mexi em mais nada.")
        return
    mudou = {k: original[k] for k in AJUSTES if k in original and atual.get(k) != original[k]}
    if not mudou:
        return
    print("  Voltando ao que estava antes...")
    lido, erro = await enviar(api, puid, mudou)
    faltou = [NOMES[k] for k, v in mudou.items() if not lido or lido.get(k) != v]
    if erro or faltou:
        print(f"  Confira no controle remoto: {', '.join(faltou) or erro}")


async def principal():
    print("Entre com a conta do ConnectLife. A senha não aparece enquanto você digita.")
    api = ConnectLifeApi(input("E-mail: ").strip(), getpass("Senha: "))
    await api.login()
    ares = [a for a in await api.get_appliances() if a.device_type_code == "006"]
    if len(ares) != 1:
        raise SystemExit(f"Esperava encontrar 1 ar portátil na conta, mas encontrei {len(ares)}.")
    puid = ares[0].puid
    original = await ler(api, puid)
    if original.get("t_power") != 1 or original.get("t_work_mode") != 2:
        raise SystemExit("Ligue o ar no modo FRIO pelo controle remoto, espere 1 minuto e rode de novo.")

    t1 = original["t_temp"]
    t2 = t1 - 1 if t1 > 16 else t1 + 1
    testes = [
        ("bipe_normal", f"Mudar a temperatura de {t1} para {t2} °C, do jeito normal.", {"t_temp": t2}, "Ele apitou? (s/n) "),
        ("bipe_desligado", f"Mudar de {t1} para {t2} °C de novo, agora pedindo para não apitar.", {"t_temp": t2, "t_beep": 0}, "Ele apitou? (s/n) "),
        ("silencioso", "Ligar o silencioso.", {"t_fan_mute": 1}, "O que mudou no ar? (barulho, vento, luz no painel, nada) "),
        ("resfriamento_rapido", "Ligar o resfriamento rápido.", {"t_super": 1}, "O que mudou no ar? (barulho, vento, luz no painel, nada) "),
    ]
    resultado = {"antes": original, "testes": {}}
    print("\nFique perto do ar. Em cada teste: Enter envia, p pula, x encerra.")
    try:
        for i, (nome, descricao, comando, pergunta) in enumerate(testes, 1):
            resposta = input(f"\nTeste {i} de {len(testes)}: {descricao} [Enter/p/x] ").strip().lower()
            if resposta == "x":
                break
            if resposta == "p":
                continue
            print("  Enviando. Observe o ar por até 45 segundos...")
            lido, erro = await enviar(api, puid, comando)
            if erro:
                print(f"  Deu erro: {erro}")
            elif lido:
                mudou = [f"{NOMES[k]} {original.get(k)} -> {lido.get(k)}" for k in AJUSTES if lido.get(k) != original.get(k)]
                print(f"  O ar informou: {', '.join(mudou) or 'nenhuma mudança'}")
            resultado["testes"][nome] = {
                "enviado": comando, "lido": lido, "erro": erro, "percebido": input(f"  {pergunta}").strip(),
            }
            with open(ARQUIVO, "w", encoding="utf-8") as f:
                json.dump(resultado, f, indent=2, ensure_ascii=False)
            await restaurar(api, puid, original)
    finally:
        print("\nConferindo se tudo voltou ao normal...")
        await restaurar(api, puid, original)


if __name__ == "__main__":
    try:
        asyncio.run(principal())
        print(f"Pronto. O resultado está em {ARQUIVO}.")
    except (KeyboardInterrupt, EOFError):
        print("\nParado. Confira os ajustes do ar no controle remoto.")
    except LifeConnectAuthError as erro:
        print(f"\nO login foi recusado: {erro}\nEspere 5 minutos antes de tentar de novo.")
    except ERROS as erro:
        print(f"\nNão deu para falar com o ConnectLife: {erro}\nConfira os ajustes do ar no controle remoto.")
