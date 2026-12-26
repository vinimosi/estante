// Instalar-Estante-3.exe: instala a Estante 3 para quem não tem Python nem Java. Feito pelo empacotar.py com o compilador de C# que já vem no Windows.
// O programa (app), o Python portátil (python) e o motor das extensões, com o Java só dele (motor), vêm dentro, no recurso "estante.zip".
// Instala só para quem está usando o computador, sem senha de administrador, em %LOCALAPPDATA%\Programs\Estante 3, com atalhos e "Estante 3" em
// Configurações > Aplicativos. Quem veio da Estante 2 pelo botão Atualizar já tem a 3 na pasta dela: é essa que muda, para não ficarem duas.
// Os dados ficam em %APPDATA%\Estante 3. Nada muda na Estante 2, no Python nem no Java do computador:
// nenhum caminho do sistema, nenhuma variável e nenhum tipo de arquivo é registrado.
// /pasta "<lugar>" instala noutra pasta, em silêncio, sem atalhos, sem registro e sem abrir: é o que o conferir.py usa.
using System;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Net.Sockets;
using System.Reflection;
using System.Windows.Forms;
using Microsoft.Win32;

class Instalador
{
    const string Titulo = "Estante 3";
    static readonly string[] Partes = { "app", "python", "motor" };

    static bool EstanteAberta()
    {
        try
        {
            using (var c = new TcpClient())
            {
                var r = c.BeginConnect("127.0.0.1", 8766, null, null);
                return r.AsyncWaitHandle.WaitOne(500) && c.Connected;
            }
        }
        catch { return false; }
    }

    const string Lista = @"Software\Microsoft\Windows\CurrentVersion\Uninstall";

    // Onde a Estante 3 já está, ou o lugar de sempre. O nome no registro não basta: "Estante" pode ser a 2 ou uma 3 que veio dela
    static string Lugar(string lista, string programas)
    {
        foreach (var nome in new[] { "Estante3", "Estante" })
            using (var k = Registry.CurrentUser.OpenSubKey(lista + "\\" + nome))
            {
                string l = k == null ? null : k.GetValue("InstallLocation") as string;
                if (!string.IsNullOrEmpty(l) && File.Exists(Path.Combine(l, "app", "Estante3.pyw"))) return l;
            }
        return Path.Combine(programas, "Estante 3");
    }

    static bool TemEstante2(string lista)
    {
        using (var k = Registry.CurrentUser.OpenSubKey(lista + "\\Estante"))
        {
            string l = k == null ? null : k.GetValue("InstallLocation") as string;
            return !string.IsNullOrEmpty(l) && File.Exists(Path.Combine(l, "app", "app.py")) && !File.Exists(Path.Combine(l, "app", "Estante3.pyw"));
        }
    }

    // um antivírus pode segurar por alguns segundos uma pasta que acabou de aparecer
    static void Insiste(Action fazer)
    {
        for (int n = 1; ; n++)
        {
            try { fazer(); return; }
            catch (Exception e) { if (n >= 20 || !(e is IOException || e is UnauthorizedAccessException)) throw; }
            System.Threading.Thread.Sleep(500);
        }
    }

    static void Atalhos(string pythonw, string estante, string app)
    {
        Type t = Type.GetTypeFromProgID("WScript.Shell");
        object sh = Activator.CreateInstance(t);
        foreach (var pasta in new[] { Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),
                                      Environment.GetFolderPath(Environment.SpecialFolder.Programs) })
        {
            object lnk = t.InvokeMember("CreateShortcut", BindingFlags.InvokeMethod, null, sh, new object[] { Path.Combine(pasta, "Estante 3.lnk") });
            Type lt = lnk.GetType();
            lt.InvokeMember("TargetPath", BindingFlags.SetProperty, null, lnk, new object[] { pythonw });
            lt.InvokeMember("Arguments", BindingFlags.SetProperty, null, lnk, new object[] { "\"" + estante + "\"" });
            lt.InvokeMember("WorkingDirectory", BindingFlags.SetProperty, null, lnk, new object[] { app });
            lt.InvokeMember("IconLocation", BindingFlags.SetProperty, null, lnk, new object[] { Path.Combine(app, "estante.ico") });
            lt.InvokeMember("Description", BindingFlags.SetProperty, null, lnk, new object[] { "Estante 3" });
            lt.InvokeMember("Save", BindingFlags.InvokeMethod, null, lnk, null);
        }
    }

    static void RegistrarDesinstalar(string base_, string app)
    {
        string versao = File.Exists(Path.Combine(app, "VERSAO.txt")) ? File.ReadAllText(Path.Combine(app, "VERSAO.txt")).Trim() : "";
        using (var k = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Uninstall\Estante3"))
        {
            k.SetValue("DisplayName", "Estante 3");
            k.SetValue("DisplayVersion", versao);
            k.SetValue("Publisher", "vinimosi");
            k.SetValue("DisplayIcon", Path.Combine(app, "estante.ico"));
            k.SetValue("InstallLocation", base_);
            k.SetValue("UninstallString", "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File \"" + Path.Combine(app, "desinstalar.ps1") + "\"");
            k.SetValue("NoModify", 1, RegistryValueKind.DWord);
            k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        bool quieto = args.Length == 2 && args[0] == "/pasta";
        string base_ = quieto ? Path.GetFullPath(args[1]) : Lugar(Lista, Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs"));
        bool tem2 = !quieto && TemEstante2(Lista);
        if (!quieto && EstanteAberta())
        {
            MessageBox.Show("A Estante 3 está aberta. Feche ela antes (clique com o botão direito no ícone dela, perto do relógio, " +
                            "e em \"Fechar\") e abra o instalador de novo.", Titulo, MessageBoxButtons.OK, MessageBoxIcon.Information);
            return 1;
        }
        bool jaTinha = Directory.Exists(Path.Combine(base_, "app"));
        var ok = quieto ? DialogResult.OK : MessageBox.Show((jaTinha ? "Atualizar a Estante 3 deste computador?" : "Instalar a Estante 3 neste computador?") +
            "\n\nO programa vai para " + base_ + " e ganha um atalho na área de trabalho e no menu Iniciar. " +
            "Seus jogos, séries e configurações ficam guardados à parte, em %APPDATA%\\Estante 3, e não se perdem." +
            (tem2 ? "\n\nVocê tem a Estante 2. A Estante 3 toma o lugar dela: primeiro traz uma cópia dos dados e confere tudo, e depois você pode tirar o programa antigo." : ""),
            "Instalar a Estante 3", MessageBoxButtons.OKCancel, MessageBoxIcon.Question);
        if (ok != DialogResult.OK) return 0;
        string nova = Path.Combine(base_, "instalando");
        var trocadas = new System.Collections.Generic.List<string>();
        var postas = new System.Collections.Generic.List<string>();
        try
        {
            Directory.CreateDirectory(base_);
            if (Directory.Exists(nova)) Insiste(() => Directory.Delete(nova, true));
            using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("estante.zip"))
            using (var z = new ZipArchive(s))
                z.ExtractToDirectory(nova);
            foreach (var parte in Partes)
            {
                string atual = Path.Combine(base_, parte), velha = Path.Combine(base_, parte + "-anterior");
                if (Directory.Exists(velha)) Insiste(() => { if (Directory.Exists(velha)) Directory.Delete(velha, true); });
                trocadas.Add(parte);
                if (Directory.Exists(atual)) Insiste(() => Directory.Move(atual, velha));
                Insiste(() => Directory.Move(Path.Combine(nova, parte), atual));
                postas.Add(parte);
            }
            try { Insiste(() => Directory.Delete(nova, true)); } catch { }  // sobra vazia: não é motivo para desfazer
            string app = Path.Combine(base_, "app"), pythonw = Path.Combine(base_, "python", "pythonw.exe"), estante = Path.Combine(app, "Estante3.pyw");
            if (quieto) return 0;
            Atalhos(pythonw, estante, app);
            RegistrarDesinstalar(base_, app);
            Process.Start(new ProcessStartInfo(pythonw, "\"" + estante + "\"") { WorkingDirectory = app, UseShellExecute = false });
            MessageBox.Show("Pronto! A Estante 3 foi " + (jaTinha ? "atualizada" : "instalada") + " e já está abrindo.\n\n" +
                (tem2 && !jaTinha ? "Comece por \"Trazer os dados\". Depois, em Ajustes, Os seus dados, dá para tirar o programa da Estante 2.\n\n" : "") +
                "Para ela marcar sozinha o que você lê nos sites, ponha a extensão no navegador: em Leitura, Fontes, " +
                "Sites que você lê no navegador.", Titulo, MessageBoxButtons.OK, MessageBoxIcon.Information);
            return 0;
        }
        catch (Exception e)
        {
            // ou troca tudo, ou nada: programa novo com Python velho não abre
            foreach (var parte in trocadas)
            {
                string atual = Path.Combine(base_, parte), velha = Path.Combine(base_, parte + "-anterior");
                try
                {
                    if (Directory.Exists(velha)) { if (Directory.Exists(atual)) Insiste(() => Directory.Delete(atual, true)); Insiste(() => Directory.Move(velha, atual)); }
                    else if (postas.Contains(parte)) Insiste(() => Directory.Delete(atual, true));  // primeira instalação: não fica pela metade
                }
                catch { }
            }
            try { if (Directory.Exists(nova)) Directory.Delete(nova, true); } catch { }
            if (quieto) { File.WriteAllText(Path.Combine(base_, "instalar.erro"), e.ToString()); return 1; }
            MessageBox.Show("Não deu para instalar: " + e.Message, Titulo, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
