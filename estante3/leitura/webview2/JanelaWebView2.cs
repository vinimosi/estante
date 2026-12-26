using System;
using System.Collections.Concurrent;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal static class JanelaWebView2
{
    private const string PrefixoLer = "__ESTANTE_LER__:";
    private static readonly object TravaSaida = new object();
    private static readonly JavaScriptSerializer Json = new JavaScriptSerializer { MaxJsonLength = 32 * 1024 * 1024 };
    private static StreamReader Entrada;
    private static StreamWriter Saida;

    [STAThread]
    private static int Main(string[] args)
    {
        Entrada = new StreamReader(Console.OpenStandardInput(), new UTF8Encoding(false));
        Saida = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false)) { AutoFlush = true };
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);

        string perfil = "";
        string url = "about:blank";
        string titulo = "Estante 3 — WebView";
        bool oculto = false;

        for (int i = 0; i < args.Length; i++)
        {
            if (args[i] == "--perfil" && i + 1 < args.Length) perfil = args[++i];
            else if (args[i] == "--url" && i + 1 < args.Length) url = args[++i];
            else if (args[i] == "--titulo" && i + 1 < args.Length) titulo = args[++i];
            else if (args[i] == "--oculto") oculto = true;
        }

        if (string.IsNullOrWhiteSpace(perfil))
        {
            Enviar(new Dictionary<string, object> { { "evento", "erro" }, { "erro", "perfil não informado" } });
            return 2;
        }

        try
        {
            using (var form = new FormaWebView(perfil, url, titulo, oculto))
            {
                Application.Run(form);
            }
            return 0;
        }
        catch (Exception ex)
        {
            Enviar(new Dictionary<string, object> { { "evento", "erro" }, { "erro", ex.GetType().Name + ": " + ex.Message } });
            return 1;
        }
    }

    internal static void Enviar(object dados)
    {
        string linha = Json.Serialize(dados);
        lock (TravaSaida)
        {
            Saida.WriteLine(linha);
            Saida.Flush();
        }
    }

    private sealed class FormaWebView : Form
    {
        private readonly string _perfil;
        private readonly string _urlInicial;
        private readonly bool _oculto;
        private readonly WebView2 _wv;
        private readonly TextBox _endereco;
        private readonly Button _voltar;
        private readonly Button _recarregar;
        private readonly ConcurrentDictionary<string, TaskCompletionSource<string>> _esperas =
            new ConcurrentDictionary<string, TaskCompletionSource<string>>();

        private string _ua = "";
        private string _lerJs = "";
        private bool _pronto;
        private bool _sessaoEnviada;
        private bool _encerrando;
        private bool _fecharDireto;

        public FormaWebView(string perfil, string urlInicial, string titulo, bool oculto)
        {
            _perfil = perfil;
            _urlInicial = string.IsNullOrWhiteSpace(urlInicial) ? "about:blank" : urlInicial;
            _oculto = oculto;

            Text = titulo;
            Width = 1020;
            Height = 820;
            MinimumSize = new Size(560, 420);

            if (oculto)
            {
                ShowInTaskbar = false;
                Opacity = 0;
                StartPosition = FormStartPosition.Manual;
                Location = new Point(-3200, -3200);
            }
            else
            {
                StartPosition = FormStartPosition.CenterScreen;
            }

            var barra = new Panel
            {
                Dock = DockStyle.Top,
                Height = 40,
                Padding = new Padding(8, 6, 8, 6),
                BackColor = Color.FromArgb(31, 30, 27),
            };

            _voltar = new Button
            {
                Text = "←",
                Width = 34,
                Dock = DockStyle.Left,
                FlatStyle = FlatStyle.Flat,
                ForeColor = Color.FromArgb(236, 233, 224),
                BackColor = Color.FromArgb(46, 44, 40),
                TabStop = false,
            };
            _voltar.FlatAppearance.BorderSize = 0;
            _voltar.Click += (s, e) => { if (_pronto && _wv.CoreWebView2.CanGoBack) _wv.CoreWebView2.GoBack(); };

            _recarregar = new Button
            {
                Text = "↻",
                Width = 34,
                Dock = DockStyle.Left,
                FlatStyle = FlatStyle.Flat,
                ForeColor = Color.FromArgb(236, 233, 224),
                BackColor = Color.FromArgb(46, 44, 40),
                TabStop = false,
            };
            _recarregar.FlatAppearance.BorderSize = 0;
            _recarregar.Click += (s, e) => { if (_pronto) _wv.CoreWebView2.Reload(); };

            var espaco = new Panel { Dock = DockStyle.Left, Width = 6 };
            _endereco = new TextBox
            {
                Dock = DockStyle.Fill,
                ReadOnly = true,
                BorderStyle = BorderStyle.FixedSingle,
                BackColor = Color.FromArgb(24, 23, 21),
                ForeColor = Color.FromArgb(220, 217, 208),
                Font = new Font("Segoe UI", 9.5f),
                Text = _urlInicial == "about:blank" ? "" : _urlInicial,
            };

            barra.Controls.Add(_endereco);
            barra.Controls.Add(espaco);
            barra.Controls.Add(_recarregar);
            barra.Controls.Add(_voltar);

            _wv = new WebView2 { Dock = DockStyle.Fill };
            Controls.Add(_wv);
            Controls.Add(barra);

            Shown += async (s, e) => await IniciarAsync();
            FormClosing += AoFechar;
        }

        private async Task IniciarAsync()
        {
            try
            {
                Directory.CreateDirectory(_perfil);
                var env = await CoreWebView2Environment.CreateAsync(null, _perfil);
                await _wv.EnsureCoreWebView2Async(env);

                var core = _wv.CoreWebView2;
                _ua = core.Settings.UserAgent ?? "";

                core.SourceChanged += (s, e) =>
                {
                    if (!IsDisposed) _endereco.Text = core.Source ?? "";
                };
                core.DocumentTitleChanged += (s, e) =>
                {
                    if (!IsDisposed && !string.IsNullOrWhiteSpace(core.DocumentTitle))
                        Text = core.DocumentTitle + " — Estante 3";
                };
                core.NewWindowRequested += (s, e) =>
                {
                    if (!string.IsNullOrWhiteSpace(e.Uri))
                    {
                        e.Handled = true;
                        core.Navigate(e.Uri);
                    }
                };
                core.WebMessageReceived += (s, e) =>
                {
                    try
                    {
                        string msg = e.TryGetWebMessageAsString();
                        if (msg != null && msg.StartsWith(PrefixoLer, StringComparison.Ordinal))
                        {
                            var d = Json.Deserialize<Dictionary<string, object>>(msg.Substring(PrefixoLer.Length));
                            string id = d != null && d.ContainsKey("id") ? Convert.ToString(d["id"]) : "";
                            string v = d != null && d.ContainsKey("v") ? Convert.ToString(d["v"]) : "{}";
                            TaskCompletionSource<string> tcs;
                            if (_esperas.TryRemove(id, out tcs)) tcs.TrySetResult(v);
                        }
                    }
                    catch { }
                };

                _pronto = true;
                Enviar(new Dictionary<string, object> { { "evento", "pronto" }, { "ua", _ua }, { "hwnd", Handle.ToInt64() } });

                if (!string.IsNullOrWhiteSpace(_urlInicial) && _urlInicial != "about:blank")
                {
                    core.Navigate(_urlInicial);
                }

                var leitor = new Thread(OuvirEntrada) { IsBackground = true };
                leitor.Start();
            }
            catch (Exception ex)
            {
                Enviar(new Dictionary<string, object> { { "evento", "erro" }, { "erro", ex.GetType().Name + ": " + ex.Message } });
                _fecharDireto = true;
                Close();
            }
        }

        private void OuvirEntrada()
        {
            try
            {
                string linha;
                while ((linha = Entrada.ReadLine()) != null)
                {
                    if (string.IsNullOrWhiteSpace(linha)) continue;
                    Dictionary<string, object> cmd;
                    try { cmd = Json.Deserialize<Dictionary<string, object>>(linha); }
                    catch { continue; }
                    if (cmd == null || !cmd.ContainsKey("acao")) continue;
                    if (IsDisposed || !IsHandleCreated) break;
                    BeginInvoke((Action)(async () => await ExecutarComandoAsync(cmd)));
                }
            }
            catch { }
            if (!IsDisposed && IsHandleCreated && !_encerrando)
            {
                try
                {
                    BeginInvoke((Action)(() =>
                    {
                        _fecharDireto = true;
                        Close();
                    }));
                }
                catch { }
            }
        }

        private async Task ExecutarComandoAsync(Dictionary<string, object> cmd)
        {
            if (!_pronto || IsDisposed) return;
            string acao = Convert.ToString(cmd["acao"]);
            string id = cmd.ContainsKey("id") ? Convert.ToString(cmd["id"]) : "";

            if (cmd.ContainsKey("ler_js") && cmd["ler_js"] != null)
            {
                _lerJs = Convert.ToString(cmd["ler_js"]);
            }

            try
            {
                if (acao == "config")
                {
                    Enviar(new Dictionary<string, object> { { "evento", "ok" }, { "id", id } });
                }
                else if (acao == "visitar")
                {
                    await VisitarAsync(cmd);
                    Enviar(new Dictionary<string, object> { { "evento", "ok" }, { "id", id } });
                }
                else if (acao == "ler")
                {
                    bool comLocais = cmd.ContainsKey("com_locais") && Convert.ToBoolean(cmd["com_locais"]);
                    var dados = await CapturarAsync(comLocais);
                    dados["evento"] = "dados";
                    dados["id"] = id;
                    Enviar(dados);
                }
                else if (acao == "concluir")
                {
                    await FinalizarComSessaoAsync();
                }
                else if (acao == "fechar")
                {
                    _fecharDireto = true;
                    Close();
                }
            }
            catch (Exception ex)
            {
                Enviar(new Dictionary<string, object> { { "evento", "erro_cmd" }, { "id", id }, { "erro", ex.Message } });
            }
        }

        private async Task VisitarAsync(Dictionary<string, object> cmd)
        {
            var core = _wv.CoreWebView2;
            var cm = core.CookieManager;

            var lista = cmd.ContainsKey("biscoitos") ? cmd["biscoitos"] as System.Collections.IEnumerable : null;
            if (lista != null)
            {
                foreach (var item in lista)
                {
                    var b = item as Dictionary<string, object>;
                    if (b == null) continue;
                    try
                    {
                        string nome = Convert.ToString(b["nome"]);
                        string valor = Convert.ToString(b["valor"]);
                        string dominio = Convert.ToString(b["dominio"]);
                        string caminho = b.ContainsKey("caminho") && b["caminho"] != null ? Convert.ToString(b["caminho"]) : "/";
                        var ck = cm.CreateCookie(nome, valor, dominio, caminho);
                        if (b.ContainsKey("seguro") && b["seguro"] != null) ck.IsSecure = Convert.ToBoolean(b["seguro"]);
                        if (b.ContainsKey("so_http") && b["so_http"] != null) ck.IsHttpOnly = Convert.ToBoolean(b["so_http"]);
                        if (b.ContainsKey("mesmo") && b["mesmo"] != null)
                        {
                            string m = Convert.ToString(b["mesmo"]);
                            if (m == "Strict") ck.SameSite = CoreWebView2CookieSameSiteKind.Strict;
                            else if (m == "Lax") ck.SameSite = CoreWebView2CookieSameSiteKind.Lax;
                            else if (m == "None") ck.SameSite = CoreWebView2CookieSameSiteKind.None;
                        }
                        if (b.ContainsKey("ate") && b["ate"] != null)
                        {
                            double ate = Convert.ToDouble(b["ate"]);
                            if (ate > 0) ck.Expires = DateTimeOffset.FromUnixTimeSeconds((long)ate).UtcDateTime;
                        }
                        cm.AddOrUpdateCookie(ck);
                    }
                    catch { }
                }
            }

            if (cmd.ContainsKey("repor_js") && cmd["repor_js"] != null)
            {
                string repor = Convert.ToString(cmd["repor_js"]);
                if (!string.IsNullOrWhiteSpace(repor))
                {
                    await core.AddScriptToExecuteOnDocumentCreatedAsync(repor);
                }
            }

            string url = cmd.ContainsKey("url") ? Convert.ToString(cmd["url"]) : "";
            if (!string.IsNullOrWhiteSpace(url))
            {
                core.Navigate(url);
            }
        }

        private async Task<Dictionary<string, object>> CapturarAsync(bool comLocais)
        {
            var core = _wv.CoreWebView2;
            var cookiesOut = new List<Dictionary<string, object>>();
            try
            {
                var lista = await core.CookieManager.GetCookiesAsync("");
                foreach (var c in lista)
                {
                    object ate = null;
                    if (!c.IsSession && c.Expires.Year > 1970)
                    {
                        ate = (double)new DateTimeOffset(c.Expires.ToUniversalTime()).ToUnixTimeSeconds();
                    }
                    string mesmo = null;
                    if (c.SameSite == CoreWebView2CookieSameSiteKind.Strict) mesmo = "Strict";
                    else if (c.SameSite == CoreWebView2CookieSameSiteKind.Lax) mesmo = "Lax";
                    else if (c.SameSite == CoreWebView2CookieSameSiteKind.None) mesmo = "None";

                    cookiesOut.Add(new Dictionary<string, object>
                    {
                        { "nome", c.Name },
                        { "valor", c.Value },
                        { "dominio", c.Domain },
                        { "caminho", string.IsNullOrEmpty(c.Path) ? "/" : c.Path },
                        { "ate", ate },
                        { "seguro", c.IsSecure },
                        { "so_http", c.IsHttpOnly },
                        { "mesmo", mesmo },
                    });
                }
            }
            catch { }

            var locaisOut = new Dictionary<string, object>();
            if (comLocais && !string.IsNullOrWhiteSpace(_lerJs))
            {
                string atual = core.Source ?? "";
                if (atual.StartsWith("http://", StringComparison.OrdinalIgnoreCase) ||
                    atual.StartsWith("https://", StringComparison.OrdinalIgnoreCase))
                {
                    string reqId = Guid.NewGuid().ToString("N");
                    var tcs = new TaskCompletionSource<string>();
                    _esperas[reqId] = tcs;
                    try
                    {
                        string wrapper = "(async()=>{try{const v=await (" + _lerJs + ");window.chrome.webview.postMessage(" +
                            Json.Serialize(PrefixoLer) + "+JSON.stringify({id:" + Json.Serialize(reqId) + ",v:v||'{}'}))}catch{window.chrome.webview.postMessage(" +
                            Json.Serialize(PrefixoLer) + "+JSON.stringify({id:" + Json.Serialize(reqId) + ",v:'{}'}))}})()";
                        await core.ExecuteScriptAsync(wrapper);
                        var terminou = await Task.WhenAny(tcs.Task, Task.Delay(2500));
                        if (terminou == tcs.Task && !string.IsNullOrWhiteSpace(tcs.Task.Result))
                        {
                            var parsed = Json.Deserialize<Dictionary<string, object>>(tcs.Task.Result);
                            if (parsed != null) locaisOut = parsed;
                        }
                    }
                    catch { }
                    finally
                    {
                        TaskCompletionSource<string> _;
                        _esperas.TryRemove(reqId, out _);
                    }
                }
            }

            return new Dictionary<string, object>
            {
                { "ua", _ua },
                { "url", core.Source ?? "" },
                { "cookies", cookiesOut },
                { "locais", locaisOut },
            };
        }

        private async Task FinalizarComSessaoAsync()
        {
            if (_encerrando) return;
            _encerrando = true;
            if (!_oculto) Hide();
            if (_pronto && !_sessaoEnviada)
            {
                _sessaoEnviada = true;
                var dados = await CapturarAsync(true);
                dados["evento"] = "sessao";
                Enviar(dados);
            }
            _fecharDireto = true;
            try { _wv.Dispose(); } catch { }
            Close();
        }

        private async void AoFechar(object sender, FormClosingEventArgs e)
        {
            if (_fecharDireto)
            {
                try { _wv.Dispose(); } catch { }
                return;
            }
            e.Cancel = true;
            await FinalizarComSessaoAsync();
        }
    }
}
