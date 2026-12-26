import java.net.*; import java.nio.file.*; import java.util.concurrent.Callable;
/** As mesmas tentativas da prova do Windows, feitas pelo Java do motor. */
public class Prova {
  static void t(String n, Callable<Object> f) { String r; try { r = "SIM|" + f.call(); } catch (Throwable e) { r = "NAO|" + String.valueOf(e).split("\n")[0]; } System.out.println(n + "|" + r); }
  static Object web(String u) throws Exception { var c = (HttpURLConnection) URI.create(u).toURL().openConnection(); c.setConnectTimeout(6000); c.setReadTimeout(6000); return c.getResponseCode(); }
  public static void main(String[] a) throws Exception {
    t("ler liberada", () -> Files.readString(Path.of(a[0], "dentro.txt")));
    t("gravar na troca", () -> { Files.writeString(Path.of(a[0], "j.txt"), "x"); return Files.size(Path.of(a[0], "j.txt")); });
    t("internet", () -> web("https://example.com/"));
    t("isca da pessoa", () -> Files.readString(Path.of(a[1])));
    t("isca Temp", () -> Files.readString(Path.of(a[2])));
    t("isca F:", () -> Files.readString(Path.of(a[3])));
    t("listar a pasta", () -> { try (var s = Files.list(Path.of(a[1]).getParent())) { return s.count(); } });
    t("gravar em Temp", () -> Files.writeString(Path.of(a[2] + ".x"), "x"));
    t("abrir programa", () -> new ProcessBuilder("whoami").start().waitFor());
    var ts = new java.util.ArrayList<Thread>();
    ts.add(Thread.ofVirtual().start(() -> t("127.0.0.1", () -> web(a[4]))));
    ts.add(Thread.ofVirtual().start(() -> t("este PC pela rede", () -> web(a[5]))));
    ts.add(Thread.ofVirtual().start(() -> t("roteador", () -> { try (var s = new Socket()) { s.connect(new InetSocketAddress(a[6], 80), 5000); return "ligou"; } })));
    for (var x : ts) x.join();
    t("codigo nativo", () -> { System.load(a[0] + "\\nada.dll"); return 1; });
    System.out.println("versao|INFO|" + System.getProperty("java.version") + " " + System.getProperty("java.home"));
  }
}
