import java.net.*; import java.util.concurrent.*;
/** Fecha ligações enquanto elas ainda estão abrindo ou lendo. 192.0.2.1 é um endereço reservado: nada sai para site nenhum. */
public class Fecha {
  public static void main(String[] a) throws Exception {
    var ex = Executors.newCachedThreadPool(); var n = Integer.parseInt(a[0]); var fim = new CountDownLatch(n); var vez = new Semaphore(60);
    for (int i = 0; i < n; i++) { vez.acquire(); var s = new Socket(); final int ms = i % 25;
      ex.execute(() -> { try { s.connect(new InetSocketAddress("192.0.2.1", 443), 3000); } catch (Throwable e) { } finally { vez.release(); fim.countDown(); } });
      ex.execute(() -> { try { Thread.sleep(ms); s.close(); } catch (Throwable e) { } }); }
    fim.await(); System.out.println("sobreviveu a " + n); System.exit(0);
  }
}
