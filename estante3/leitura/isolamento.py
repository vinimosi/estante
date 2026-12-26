"""Abre um programa dentro de um AppContainer do Windows, num Job, com a conversa só por stdin e stdout.

O programa preso só enxerga as pastas do Windows e as que forem concedidas aqui; não abre outros programas e morre junto com a Estante.
"""
import ctypes
import msvcrt
import os
import subprocess
from ctypes import wintypes as w

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
adv = ctypes.WinDLL("advapi32", use_last_error=True)
env = ctypes.WinDLL("userenv")
P = ctypes.c_void_p
INTERNET = "S-1-15-3-1"  # internetClient: só a internet, sem a rede da casa


class SidEAtributo(ctypes.Structure):
    _fields_ = [("Sid", P), ("Attributes", w.DWORD)]


class Capacidades(ctypes.Structure):
    _fields_ = [("AppContainerSid", P), ("Capabilities", ctypes.POINTER(SidEAtributo)), ("CapabilityCount", w.DWORD), ("Reserved", w.DWORD)]


class Inicio(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("a", w.LPWSTR), ("b", w.LPWSTR), ("c", w.LPWSTR), ("x", w.DWORD * 7), ("dwFlags", w.DWORD),
                ("wShowWindow", w.WORD), ("cbReserved2", w.WORD), ("r2", P), ("hStdInput", w.HANDLE), ("hStdOutput", w.HANDLE),
                ("hStdError", w.HANDLE), ("lpAttributeList", P)]


class Processo(ctypes.Structure):
    _fields_ = [("hProcess", w.HANDLE), ("hThread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


class Basico(ctypes.Structure):
    _fields_ = [("t1", ctypes.c_int64), ("t2", ctypes.c_int64), ("LimitFlags", w.DWORD), ("m1", ctypes.c_size_t), ("m2", ctypes.c_size_t),
                ("ActiveProcessLimit", w.DWORD), ("af", ctypes.c_size_t), ("pc", w.DWORD), ("sc", w.DWORD)]


class Limites(ctypes.Structure):
    _fields_ = [("basico", Basico), ("io", ctypes.c_uint64 * 6), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]


def _f(dll, nome, volta, *args):
    f = getattr(dll, nome)
    f.restype, f.argtypes = volta, args
    return f


_derivar = _f(env, "DeriveAppContainerSidFromAppContainerName", ctypes.c_long, w.LPCWSTR, ctypes.POINTER(P))
_perfil = _f(env, "CreateAppContainerProfile", ctypes.c_long, w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, P, w.DWORD, ctypes.POINTER(P))
_sem_perfil = _f(env, "DeleteAppContainerProfile", ctypes.c_long, w.LPCWSTR)
_sid_texto = _f(adv, "ConvertSidToStringSidW", w.BOOL, P, ctypes.POINTER(w.LPWSTR))
_texto_sid = _f(adv, "ConvertStringSidToSidW", w.BOOL, w.LPCWSTR, ctypes.POINTER(P))
_lista = _f(k32, "InitializeProcThreadAttributeList", w.BOOL, P, w.DWORD, w.DWORD, ctypes.POINTER(ctypes.c_size_t))
_por = _f(k32, "UpdateProcThreadAttribute", w.BOOL, P, w.DWORD, ctypes.c_size_t, P, ctypes.c_size_t, P, P)
_criar = _f(k32, "CreateProcessW", w.BOOL, w.LPCWSTR, w.LPWSTR, P, P, w.BOOL, w.DWORD, P, w.LPCWSTR, P, ctypes.POINTER(Processo))
_job = _f(k32, "CreateJobObjectW", w.HANDLE, P, w.LPCWSTR)
_job_por = _f(k32, "SetInformationJobObject", w.BOOL, w.HANDLE, ctypes.c_int, P, w.DWORD)
_job_ler = _f(k32, "QueryInformationJobObject", w.BOOL, w.HANDLE, ctypes.c_int, P, w.DWORD, P)
_esperar = _f(k32, "WaitForSingleObject", w.DWORD, w.HANDLE, w.DWORD)
_codigo = _f(k32, "GetExitCodeProcess", w.BOOL, w.HANDLE, ctypes.POINTER(w.DWORD))
_matar = _f(k32, "TerminateJobObject", w.BOOL, w.HANDLE, w.UINT)
_fechar = _f(k32, "CloseHandle", w.BOOL, w.HANDLE)
_abrir_programa = _f(k32, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
_por_no_grupo = _f(k32, "AssignProcessToJobObject", w.BOOL, w.HANDLE, w.HANDLE)


def _ok(certo, o_que):
    if not certo:
        raise ctypes.WinError(ctypes.get_last_error(), o_que)


def prender(pid, memoria=0):
    """Um programa que a Estante abriu (e o que ele abrir) fecha junto com ela, mesmo que ela caia. Com memoria, o Windows fecha quem passar disso."""
    job, lim, h = _job(None, None), Limites(), None
    _ok(job, "CreateJobObject")
    lim.basico.LimitFlags, lim.JobMemoryLimit = 0x2000 | 0x400 | (0x200 if memoria else 0), memoria
    try:
        _ok(_job_por(job, 9, ctypes.byref(lim), ctypes.sizeof(lim)), "SetInformationJobObject")
        h = _abrir_programa(0x101, False, pid)  # 0x101: pôr no grupo e terminar
        _ok(h and _por_no_grupo(job, h), "AssignProcessToJobObject")
    except OSError:
        _fechar(job)
        raise
    finally:
        if h:
            _fechar(h)
    return job


def soltar(job):
    """Fecha tudo o que estiver no grupo."""
    _matar(job, 1)
    _fechar(job)


def sid_da_caixa(nome):
    s, t = P(), w.LPWSTR()
    if _derivar(nome, ctypes.byref(s)):
        raise OSError("O Windows não criou a identidade da caixa.")
    _ok(_sid_texto(s, ctypes.byref(t)), "ConvertSidToStringSid")
    return s, t.value


def criar_perfil(nome):
    """O Windows só abre a caixa se ela tiver um perfil (uma pasta vazia em AppData e um registro)."""
    s = P()
    r = _perfil(nome, nome, "Extensões da Estante, sem acesso aos seus arquivos", None, 0, ctypes.byref(s)) & 0xFFFFFFFF
    if r not in (0, 0x800700B7):  # 0x800700B7: já existe
        raise ctypes.WinError(r & 0xFFFF, f"CreateAppContainerProfile {r:#x}")
    return not r


def apagar_perfil(nome):
    r = _sem_perfil(nome) & 0xFFFFFFFF
    if r:
        raise OSError(f"DeleteAppContainerProfile {r:#x}")


def conceder(nome, pasta, gravar=False):
    """Libera uma pasta da Estante para a caixa. Nunca chamar com uma pasta da pessoa."""
    direito = "(OI)(CI)(M)" if gravar else "(OI)(CI)(RX)"
    subprocess.run(["icacls", str(pasta), "/grant", f"*{sid_da_caixa(nome)[1]}:{direito}", "/Q"], check=True, capture_output=True,
                   creationflags=subprocess.CREATE_NO_WINDOW)


class Preso:
    def __init__(self, nome, comando, pasta, ambiente=None, memoria=512 << 20, internet=True, rigor=False):
        sid, _ = sid_da_caixa(nome)
        cap = Capacidades(sid, None, 0, 0)
        if internet:
            s = P()
            _ok(_texto_sid(INTERNET, ctypes.byref(s)), "ConvertStringSidToSid")
            caps = (SidEAtributo * 1)(SidEAtributo(s, 4))
            cap.Capabilities, cap.CapabilityCount = caps, 1
        self.job = _job(None, None)
        _ok(self.job, "CreateJobObject")
        lim = Limites()
        # memória por processo, um processo só, morrer com a Estante, sem caixa de erro do Windows
        lim.basico.LimitFlags, lim.basico.ActiveProcessLimit, lim.ProcessMemoryLimit = 0x100 | 0x8 | 0x2000 | 0x400, 1, memoria
        _ok(_job_por(self.job, 9, ctypes.byref(lim), ctypes.sizeof(lim)), "SetInformationJobObject")
        tela = w.DWORD(0xFF)  # área de transferência, atalhos globais, desligar etc.
        _ok(_job_por(self.job, 4, ctypes.byref(tela), 4), "restrições de tela")

        dele, nossos = [], []
        for le_ele in (True, False, False):
            r, g = os.pipe()
            d, n = (r, g) if le_ele else (g, r)
            os.set_inheritable(d, True)
            dele.append(d), nossos.append(n)
        cabos = (w.HANDLE * 3)(*[msvcrt.get_osfhandle(d) for d in dele])
        jobs, filhos = (w.HANDLE * 1)(self.job), w.DWORD(1)  # 1: proibido abrir outros programas
        tam = ctypes.c_size_t()
        # O Windows derruba quem está na caixa ao usar uma ligação recém-fechada (fora dela, é só um erro). O Java faz isso
        # sempre que desiste de um site. Desliga essa checagem; o que o programa alcança não muda (provas/Fecha.java).
        regra = ctypes.c_uint64(0 if rigor else 0x2 << 24)
        _lista(None, 5, 0, ctypes.byref(tam))
        lista = ctypes.create_string_buffer(tam.value)
        _ok(_lista(lista, 5, 0, ctypes.byref(tam)), "lista de atributos")
        for chave, valor in ((0x20009, cap), (0x20002, cabos), (0x2000D, jobs), (0x2000E, filhos), (0x20007, regra)):
            _ok(_por(lista, 0, chave, ctypes.byref(valor), ctypes.sizeof(valor), None, None), hex(chave))
        # 0x8: sem console, porque o console do Windows é outro programa e a caixa não deixa abrir nenhum
        ini, pr = Inicio(), Processo()
        ini.cb, ini.dwFlags = ctypes.sizeof(ini), 0x100
        ini.hStdInput, ini.hStdOutput, ini.hStdError = cabos
        ini.lpAttributeList = ctypes.cast(lista, P)
        # o Windows exige LOCALAPPDATA e troca o valor pela pasta da própria caixa
        amb = {"SystemRoot": os.environ["SystemRoot"], "LOCALAPPDATA": os.environ["LOCALAPPDATA"], "TEMP": str(pasta), "TMP": str(pasta), **(ambiente or {})}
        bloco = ctypes.create_unicode_buffer("".join(f"{a}={b}\0" for a, b in sorted(amb.items(), key=lambda x: x[0].upper())) + "\0")
        linha = ctypes.create_unicode_buffer(subprocess.list2cmdline(map(str, comando)))
        try:
            _ok(_criar(str(comando[0]), linha, None, None, True, 0x80000 | 0x400 | 0x8, bloco, str(pasta), ctypes.byref(ini), ctypes.byref(pr)), "CreateProcess")
        except OSError:
            for n in nossos:
                os.close(n)
            _fechar(self.job)
            raise
        finally:
            for d in dele:
                os.close(d)
        _fechar(pr.hThread)
        self._h, self.pid = pr.hProcess, pr.pid
        self.entrada, self.saida, self.erros = os.fdopen(nossos[0], "wb"), os.fdopen(nossos[1], "rb"), os.fdopen(nossos[2], "rb")

    def esperar(self, segundos):
        """O código de saída, ou None se ainda está rodando."""
        if _esperar(self._h, int(segundos * 1000)):
            return None
        c = w.DWORD()
        _codigo(self._h, ctypes.byref(c))
        return c.value

    def pico(self):
        lim = Limites()
        _job_ler(self.job, 9, ctypes.byref(lim), ctypes.sizeof(lim), None)
        return lim.PeakProcessMemoryUsed

    def matar(self):
        _matar(self.job, 1)
