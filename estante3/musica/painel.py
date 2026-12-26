"""O painel de mídia do próprio Windows (o das teclas de volume): o que toca, a capa, a posição e os botões. Sem conta nenhuma."""
import asyncio
import os
import threading

STATUS = {0: "fechado", 1: "aberto", 2: "mudando", 3: "parado", 4: "tocando", 5: "pausado"}
TIPO = {1: "musica", 2: "video", 3: "imagem"}
_laco, _trava = None, threading.Lock()


def _rodar(coro, espera=5):
    """O painel é lido numa linha só dele, sempre a mesma."""
    global _laco
    with _trava:
        if _laco is None:
            _laco = asyncio.new_event_loop()
            threading.Thread(target=_laco.run_forever, daemon=True, name="painel").start()
    f = asyncio.run_coroutine_threadsafe(coro, _laco)
    try:
        return f.result(espera)
    except TimeoutError:
        f.cancel()
        raise


def motivo():
    """"" quando dá para ler o painel; senão, o porquê."""
    if os.name != "nt":
        return "O painel de mídia é do Windows."
    try:
        import winrt.windows.media.control  # noqa: F401
        import winrt.windows.storage.streams  # noqa: F401
    except ImportError:
        return "Falta um componente pequeno do Windows para a Estante saber o que está tocando."
    return ""


async def _sessoes():
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Gerente
    g = await Gerente.request_async()
    atual, vistos, out = g.get_current_session(), {}, []
    for s in g.get_sessions():
        app = s.source_app_user_model_id or "?"
        vistos[app] = vistos.get(app, 0) + 1
        out.append((app if vistos[app] == 1 else f"{app}#{vistos[app]}", s))
    return out, atual.source_app_user_model_id if atual else ""


async def _imagem(ref):
    from winrt.windows.storage.streams import DataReader
    fluxo = await ref.open_read_async()
    if not 0 < fluxo.size <= 15_000_000:
        return None
    leitor = DataReader(fluxo)
    await leitor.load_async(fluxo.size)
    b = bytearray(fluxo.size)
    leitor.read_bytes(b)
    return bytes(b)


def _tipo(info):
    """Alguns programas dizem se é música ou vídeo. Ler isso pede um componente do Windows que pode não estar instalado: sem ele, fica sem dizer."""
    try:
        return TIPO.get(int(info.playback_type or 0), "")
    except (ImportError, TypeError):
        return ""


async def _ler(quer_capa):
    todas, atual = await _sessoes()
    seg, out = (lambda v: v.total_seconds() if hasattr(v, "total_seconds") else float(v or 0) / 1e7), []
    for app, s in todas:
        try:
            p, info, t = await s.try_get_media_properties_async(), s.get_playback_info(), s.get_timeline_properties()
            c = info.controls
        except Exception as e:
            print("[musica] uma sessão não deu para ler:", type(e).__name__)
            continue
        try:
            quando = t.last_updated_time.timestamp()
        except (OSError, OverflowError, ValueError):
            quando = 0.0
        d = {"app": app, "titulo": p.title or "", "artista": p.artist or "", "album": p.album_title or "", "atual": app == atual,
             "tipo": _tipo(info), "status": STATUS.get(int(info.playback_status), "parado"),
             "posicao": seg(t.position), "duracao": max(0.0, seg(t.end_time) - seg(t.start_time)), "atualizado": quando, "ritmo": info.playback_rate or 1.0,
             "botoes": {"tocar": bool(c.is_play_enabled), "pausar": bool(c.is_pause_enabled), "anterior": bool(c.is_previous_enabled),
                        "proximo": bool(c.is_next_enabled), "posicao": bool(c.is_playback_position_enabled)}}
        if p.thumbnail and quer_capa(d):
            try:
                d["capa"] = await _imagem(p.thumbnail)
            except Exception as e:
                print("[musica] a capa não deu para ler:", type(e).__name__)
        out.append(d)
    return out


async def _comando(app, acao, segundos):
    for a, s in (await _sessoes())[0]:
        if a == app:
            if acao == "posicao":
                return bool(await s.try_change_playback_position_async(int(max(0.0, segundos) * 1e7)))
            return bool(await {"tocar": s.try_play_async, "pausar": s.try_pause_async, "anterior": s.try_skip_previous_async, "proximo": s.try_skip_next_async}[acao]())
    return False


def ler(quer_capa=lambda s: False):
    """Tudo o que o painel mostra agora. Nos testes, um painel de mentira entra no lugar."""
    return _rodar(_ler(quer_capa))


def comando(app, acao, segundos=0.0):
    return _rodar(_comando(app, acao, segundos))
